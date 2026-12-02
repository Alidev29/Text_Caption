"""Comparison build: transcribe one clip several ways and write the results side by side.

    Compare.cmd <clip>   (python -m textcaption.compare <clip> inside the unzipped folder)

Round 2: the Gulf/Saudi model and turbo without a prompt are out (round 1 results).
All runs use turbo with a prompt; they compare speed settings (beam search or greedy)
and a prompt written with hamza and punctuation. The owner picks the fastest run that
still writes their dialect well, within 40 minutes per hour of audio.
"""

import re
import shutil
import sys
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

from textcaption import captions, markdown, srt
from textcaption.audio import NoAudio, to_wav
from textcaption.whisper import Settings, WhisperFailed, run

TURBO = "ggml-large-v3-turbo-q8_0.bin"
VAD = "ggml-silero-v5.1.2.bin"
LIMIT_MINUTES_PER_HOUR = 40

# Written the way the owner speaks: Gulf Arabic with English words kept in Latin letters.
# Whisper copies the style of its prompt, so this nudges it to do the same.
PROMPT_1 = "هذا تسجيل باللهجة الخليجية فيه كلمات إنجليزية مثل meeting و project و deadline."
# PROMPT_1 written with hamza and punctuation (one word added to carry a hamza), so the
# text may come out with them too. Only the style changes, so C/D compare fairly with A/B.
PROMPT_2 = "هذا تسجيل باللهجة الخليجية، وفيه أحيانًا كلمات إنجليزية، مثل: meeting و project و deadline."
WARM_UP_SECONDS = 30


@dataclass(frozen=True)
class Run:
    key: str
    title: str
    model_file: str
    gpu: bool
    prompt: str | None = None
    greedy: bool = False

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "_", self.title.lower()).strip("_")


RUNS = [
    Run("A", "graphics, prompt 1, beam search", TURBO, gpu=True, prompt=PROMPT_1),  # round 1's best (D)
    Run("B", "graphics, prompt 1, greedy", TURBO, gpu=True, prompt=PROMPT_1, greedy=True),
    Run("C", "graphics, prompt 2, beam search", TURBO, gpu=True, prompt=PROMPT_2),
    Run("D", "graphics, prompt 2, greedy", TURBO, gpu=True, prompt=PROMPT_2, greedy=True),
    # The full app falls back to the CPU when the graphics chip fails: how fast is that?
    Run("E", "CPU only, prompt 2, greedy", TURBO, gpu=False, prompt=PROMPT_2, greedy=True),
]


@dataclass
class RunReport:
    run: Run
    status: str                      # "ok", "failed: <reason>" or "skipped: <reason>"
    seconds: float | None = None
    device: str | None = None        # what whisper-cli really used
    minutes_per_hour: float | None = None  # transcription time per hour of audio, model loading left out
    language: str | None = None
    load_seconds: float | None = None      # model loading (paid once per file)


def result_dir(clip: Path) -> Path:
    """<stem>_compare next to the clip; never an existing folder."""
    base = clip.parent / f"{clip.stem}_compare"
    folder, n = base, 1
    while folder.exists():
        n += 1
        folder = base.with_name(f"{base.name} ({n})")
    folder.mkdir()
    return folder


def _tool(root: Path, name: str) -> Path:
    """bin/<name>.exe on Windows; a .cmd or bare file in tests."""
    for candidate in (f"{name}.exe", f"{name}.cmd", name):
        if (root / "bin" / candidate).exists():
            return root / "bin" / candidate
    raise FileNotFoundError(f"bin/{name} is missing from {root}")


def results_text(clip_name: str, audio_seconds: float, reports: list[RunReport]) -> str:
    rows = [f"Text Caption comparison: {clip_name}",
            f"Audio length: {markdown.clock(audio_seconds)}",
            f"Limit: {LIMIT_MINUTES_PER_HOUR} minutes per hour of audio.",
            "",
            f"{'Run':<4}{'Title':<42}{'Device':<8}{'Time (s)':>9}{'Load (s)':>9}{'Min/hour':>10}  {'Lang':<5}Status"]
    for r in reports:
        time_s = f"{r.seconds:.1f}" if r.seconds is not None else "-"
        per_hour = f"{r.minutes_per_hour:.1f}" if r.minutes_per_hour is not None else "-"
        load = f"{r.load_seconds:.1f}" if r.load_seconds is not None else "-"
        note = ""
        if r.run.gpu and r.device == "cpu":
            note = "  (graphics not used (fell back to CPU))"
        rows.append(f"{r.run.key:<4}{r.run.title:<42}{r.device or '-':<8}{time_s:>9}{load:>9}{per_hour:>10}"
                    f"  {r.language or '-':<5}{r.status}{note}")
    rows += ["",
             "Min/hour leaves out model loading (paid once per file). Values close to 40 need",
             "the 1-hour check: a laptop slows down as it warms up over a long recording.",
             "Speed differences of less than 15% between runs are normal variation (heat, memory)."]
    return "\n".join(rows) + "\n"


def _one_run(run_: Run, root: Path, wav: Path, work: Path, audio_seconds: float,
             out: Path, title: str, say=print) -> RunReport:
    model = root / "models" / run_.model_file
    if not model.exists():
        return RunReport(run_, "skipped: model not available")
    settings = Settings(model, run_.gpu, root / "models" / VAD, run_.prompt, run_.greedy)
    try:
        return _transcribe_and_write(run_, root, settings, wav, work, audio_seconds, out, title, say)
    except WhisperFailed as exc:
        return RunReport(run_, f"failed: {exc}")
    except Exception as exc:  # anything else (bad output, missing program): this run only
        return RunReport(run_, f"failed: {type(exc).__name__}: {exc}")


def _transcribe_and_write(run_: Run, root: Path, settings: Settings, wav: Path, work: Path,
                          audio_seconds: float, out: Path, title: str, say) -> RunReport:
    def tick(elapsed: float) -> None:
        say(f"  still working ... {markdown.clock(elapsed)}")
    # hidden=False: whisper-cli shares this console, so closing the window stops it too.
    result = run(_tool(root, "whisper-cli"), settings, wav, work, hidden=False, on_tick=tick)
    words = result.transcript.words
    lines = captions.split_lines(words)
    name = f"{run_.key}_{run_.slug}"
    (out / f"{name}.srt").write_text(srt.render(lines), encoding="utf-8", newline="\n")
    if run_.key == "A":  # CapCut check: does Arabic show right with or without a BOM?
        (out / f"{name}_BOM.srt").write_text(srt.render(lines, bom=True), encoding="utf-8", newline="\n")
    (out / f"{name}.md").write_text(markdown.render(title, markdown.paragraphs(words)),
                                    encoding="utf-8", newline="\n")
    busy = result.seconds  # without whisper-cli's own timings, count the whole run
    if result.load_seconds is not None and result.total_seconds is not None:
        busy = result.total_seconds - result.load_seconds
    per_hour = busy / audio_seconds * 60 if audio_seconds > 0 else None
    return RunReport(run_, "ok", result.seconds, result.device, per_hour,
                     result.transcript.language, result.load_seconds)


def warm_up_clip(wav: Path, dst: Path, seconds: float = WARM_UP_SECONDS) -> Path:
    """The first seconds of wav, for a short untimed run before the timed ones."""
    with wave.open(str(wav)) as src, wave.open(str(dst), "wb") as out:
        out.setparams(src.getparams())  # the frame count is corrected when out is closed
        out.writeframes(src.readframes(int(seconds * src.getframerate())))
    return dst


def _warm_up(root: Path, wav: Path, work: Path) -> None:
    """Pay one-time costs (graphics driver setup, cold memory) before run A is timed."""
    model = root / "models" / TURBO
    if not model.exists():
        return
    try:
        run(_tool(root, "whisper-cli"), Settings(model, True, root / "models" / VAD, PROMPT_1),
            warm_up_clip(wav, work / "warmup.wav"), work, hidden=False)
    except Exception:  # a broken graphics chip shows up in the real runs; not here
        pass


def compare(clip: Path, root: Path, runs: list[Run] = RUNS, say=print) -> list[RunReport]:
    # A folder of its own: a second clip dropped while this one runs must not share files.
    work = Path(tempfile.mkdtemp(prefix="work-", dir=root))
    try:
        say("Extracting the audio ...")
        wav = work / "audio.wav"
        audio_seconds = to_wav(str(_tool(root, "ffmpeg")), clip, wav)
        out = result_dir(clip)
        say("Warming up (not timed) ...")
        _warm_up(root, wav, work)
        reports = []
        for run_ in runs:
            say(f"Run {run_.key}: {run_.title} ...")
            report = _one_run(run_, root, wav, work, audio_seconds, out, clip.stem, say)
            say(f"  {report.status}" + (f", {report.seconds:.1f} s on {report.device}" if report.seconds else ""))
            reports.append(report)
        text = results_text(clip.name, audio_seconds, reports)
        (out / "results.txt").write_text(text, encoding="utf-8", newline="\n")
        say(f"\n{text}\nResults are in: {out}")
        return reports
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str], root: Path) -> int:
    if not argv:
        print("Drag a clip (5-10 minutes) onto Compare.cmd.")
        return 2
    codes = []
    for raw in argv:  # several dropped clips: one after the other
        clip = Path(raw)
        print(f"\n=== {clip.name} ===")
        try:
            reports = compare(clip, root)
            codes.append(0 if any(r.status == "ok" for r in reports) else 1)
        except NoAudio:
            print("This file has no audio track.")
            codes.append(2)
        except (RuntimeError, OSError) as exc:  # ffmpeg could not read it, or a folder is read-only
            print(f"Could not read this file or write next to it: {exc}")
            codes.append(1)
    return min(codes)  # 0 if any clip worked


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path(__file__).resolve().parents[2]))
