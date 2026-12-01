"""Comparison build: transcribe one clip several ways and write the results side by side.

    Compare.cmd <clip>   (python -m textcaption.compare <clip> inside the unzipped folder)

The owner reads the .md files, imports the .srt files into CapCut, and picks the run
that writes their dialect best within 40 minutes per hour of audio.
"""

import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from textcaption import captions, markdown, srt
from textcaption.audio import NoAudio, to_wav
from textcaption.whisper import Settings, WhisperFailed, run

TURBO = "ggml-large-v3-turbo-q8_0.bin"
DIALECT = "ggml-dialect-q8_0.bin"
VAD = "ggml-silero-v5.1.2.bin"
LIMIT_MINUTES_PER_HOUR = 40

# Written the way the owner speaks: Gulf Arabic with English words kept in Latin letters.
# Whisper copies the style of its prompt, so this nudges it to do the same.
MIXED_PROMPT = "هذا تسجيل باللهجة الخليجية فيه كلمات إنجليزية مثل meeting و project و deadline."


@dataclass(frozen=True)
class Run:
    key: str
    title: str
    model_file: str
    gpu: bool
    prompt: str | None = None

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "_", self.title.lower()).strip("_")


RUNS = [
    Run("A", "turbo, graphics", TURBO, gpu=True),
    Run("B", "turbo, CPU only", TURBO, gpu=False),
    Run("C", "Gulf/Saudi model, graphics", DIALECT, gpu=True),
    Run("D", "turbo, graphics, mixed-language prompt", TURBO, gpu=True, prompt=MIXED_PROMPT),
]


@dataclass
class RunReport:
    run: Run
    status: str                      # "ok", "failed: <reason>" or "skipped: <reason>"
    seconds: float | None = None
    device: str | None = None        # what whisper-cli really used
    minutes_per_hour: float | None = None
    language: str | None = None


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
            f"{'Run':<4}{'Title':<42}{'Device':<8}{'Time (s)':>9}{'Min/hour':>10}  {'Lang':<5}Status"]
    for r in reports:
        time_s = f"{r.seconds:.1f}" if r.seconds is not None else "-"
        per_hour = f"{r.minutes_per_hour:.1f}" if r.minutes_per_hour is not None else "-"
        note = ""
        if r.run.gpu and r.device == "cpu":
            note = "  (graphics not used (fell back to CPU))"
        rows.append(f"{r.run.key:<4}{r.run.title:<42}{r.device or '-':<8}{time_s:>9}{per_hour:>10}"
                    f"  {r.language or '-':<5}{r.status}{note}")
    return "\n".join(rows) + "\n"


def _one_run(run_: Run, root: Path, wav: Path, work: Path, audio_seconds: float,
             out: Path, title: str) -> RunReport:
    model = root / "models" / run_.model_file
    if not model.exists():
        return RunReport(run_, "skipped: model not available")
    settings = Settings(model, run_.gpu, root / "models" / VAD, run_.prompt)
    try:
        result = run(_tool(root, "whisper-cli"), settings, wav, work)
    except WhisperFailed as exc:
        reason = " | ".join(str(exc).splitlines()[-2:])
        return RunReport(run_, f"failed: {reason}")
    words = result.transcript.words
    lines = captions.split_lines(words)
    name = f"{run_.key}_{run_.slug}"
    (out / f"{name}.srt").write_text(srt.render(lines), encoding="utf-8", newline="\n")
    if run_.key == "A":  # CapCut check: does Arabic show right with or without a BOM?
        (out / f"{name}_BOM.srt").write_text(srt.render(lines, bom=True), encoding="utf-8", newline="\n")
    (out / f"{name}.md").write_text(markdown.render(title, markdown.paragraphs(words)),
                                    encoding="utf-8", newline="\n")
    per_hour = result.seconds / audio_seconds * 60 if audio_seconds > 0 else None
    return RunReport(run_, "ok", result.seconds, result.device, per_hour, result.transcript.language)


def compare(clip: Path, root: Path, runs: list[Run] = RUNS, say=print) -> list[RunReport]:
    work = root / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        say("Extracting the audio ...")
        wav = work / "audio.wav"
        audio_seconds = to_wav(str(_tool(root, "ffmpeg")), clip, wav)
        out = result_dir(clip)
        reports = []
        for run_ in runs:
            say(f"Run {run_.key}: {run_.title} ...")
            report = _one_run(run_, root, wav, work, audio_seconds, out, clip.stem)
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
        print("Drag a clip (2-3 minutes) onto Compare.cmd.")
        return 2
    clip = Path(argv[0])
    try:
        reports = compare(clip, root)
    except NoAudio:
        print("This file has no audio track.")
        return 2
    return 0 if any(r.status == "ok" for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], Path(__file__).resolve().parents[2]))
