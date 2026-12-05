"""One file → its .srt and/or .md: audio out with ffmpeg, words from whisper-cli, then the text files.

The graphics chip is tried first. If whisper-cli fails on it, the words it heard before failing are
kept and only the rest of the file is done on the CPU. The failure is remembered (gpustate), so the
next files don't wait for it to fail again.
"""

import errno
import logging
import shutil
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable

from textcaption import captions, gpustate, markdown, outputs, srt
from textcaption.align import ScriptMismatch
from textcaption.audio import NoAudio, cut_wav, to_wav, wav_seconds
from textcaption.outputs import CannotWrite
from textcaption.prefs import Prefs
from textcaption.script import ScriptUnreadable
from textcaption.tools import ToolMissing, Tools
from textcaption.whisper import RunResult, Settings, Stopped, WhisperFailed, run
from textcaption.whisperjson import Transcript, parse_segments

log = logging.getLogger(__name__)

# The owner's choice from comparison round 2 (run C): turbo, beam search, this prompt.
MODEL = "ggml-large-v3-turbo-q8_0.bin"
# Comparison build: the 8-bit model in use and a lighter 5-bit one; each present one runs.
MAIN_MODELS = {"q8": "ggml-large-v3-turbo-q8_0.bin", "q5": "ggml-large-v3-turbo-q5_0.bin"}
VAD = "ggml-silero-v5.1.2.bin"
# Whisper copies the style of its prompt: Gulf Arabic with English words kept in Latin letters.
PROMPT = "هذا تسجيل باللهجة الخليجية، وفيه أحيانًا كلمات إنجليزية، مثل: meeting و project و deadline."


# After a graphics failure this close to the end, the CPU is not started for what is left.
MIN_REST_SECONDS = 1.0

# How ffmpeg says "disk full" on Linux and on Windows.
NO_SPACE = ("No space left", "There is not enough space")


class NoSpeech(Exception):
    """Whisper found no words (silence or music only)."""


def heard_words(tools: Tools, settings: Settings, wav: Path, work: Path, home: Path,
           on_progress: Callable[[int], None], on_cpu_fallback: Callable[[], None],
           should_stop: Callable[[], bool] | None = None, always_try_gpu: bool = False) -> RunResult:
    """always_try_gpu: ignore a remembered failure (the model comparison tries each model)."""
    if not (always_try_gpu or gpustate.gpu_allowed(home)):
        return _cpu_run(tools, settings, wav, work, on_progress, should_stop)
    t0 = time.perf_counter()
    try:
        return run(tools.whisper_cli, settings, wav, work, on_progress=on_progress, should_stop=should_stop)
    except WhisperFailed as exc:
        log.warning("graphics chip failed after %d live segments: %s", len(exc.heard), exc)
        failed = exc
    if not failed.heard:  # nothing heard yet: the whole file on the CPU
        on_cpu_fallback()
        result = _cpu_run(tools, settings, wav, work, on_progress, should_stop)
        gpustate.remember_failure(home, str(failed))  # only now is it clear the graphics chip was the problem
        result.graphics_failed = True
        return result
    # Keep what the graphics chip heard; the CPU starts where its last word ended.
    cut_ms = max(seg["offsets"]["to"] for seg in failed.heard)
    cut = cut_ms / 1000
    if wav_seconds(wav) - cut < MIN_REST_SECONDS:  # it failed at the very end: nothing worth a CPU run
        log.info("graphics chip failed %.1f s before the end; keeping what it heard", wav_seconds(wav) - cut)
        return RunResult(parse_segments(failed.heard, failed.language or ""), time.perf_counter() - t0, "gpu",
                         graphics_failed=True)
    on_cpu_fallback()
    # The language whisper detected from the start of the file, not guessed again from the middle.
    if settings.language == "auto" and failed.language:
        settings = replace(settings, language=failed.language)
    done = failed.percent or 0  # whisper's own percent, so progress carries on from the same number

    def rest_progress(percent: int) -> None:  # the CPU's 0-100 % covers only the rest
        on_progress(done + (100 - done) * percent // 100)

    result = _cpu_run(tools, settings, cut_wav(wav, work / "rest.wav", cut), work, rest_progress, should_stop)
    gpustate.remember_failure(home, str(failed))
    # Both parts' words in one list, the rest's times moved back by the cut, then read together
    # (punctuation at the start of the rest joins the word before it).
    after = [{"text": seg["text"], "offsets": {"from": seg["offsets"]["from"] + cut_ms,
                                               "to": seg["offsets"]["to"] + cut_ms}} for seg in result.heard]
    words = parse_segments(failed.heard + after, result.transcript.language).words
    log.info("went on with the CPU at %.1f s: %d live segments before, %d after", cut, len(failed.heard), len(after))
    # Whisper's own timings cover only the CPU part, so the whole wall time is counted instead.
    return RunResult(Transcript(result.transcript.language, words), time.perf_counter() - t0,
                     result.device, graphics_failed=True)


def _cpu_run(tools: Tools, settings: Settings, wav: Path, work: Path, on_progress: Callable[[int], None],
             should_stop: Callable[[], bool] | None) -> RunResult:
    return run(tools.whisper_cli, replace(settings, gpu=False), wav, work, on_progress=on_progress,
               should_stop=should_stop)


def timing_line(name: str, result: RunResult, audio_seconds: float) -> str:
    """One line of a timing file: "q8  12.3 s  33.0 min/hour  device=gpu"."""
    busy = result.seconds  # without whisper-cli's own timings, count the whole run
    if result.load_seconds is not None and result.total_seconds is not None:
        busy = result.total_seconds - result.load_seconds  # model loading left out, as in the comparisons
    per_hour = busy / audio_seconds * 60 if audio_seconds > 0 else 0.0
    device = result.device + (" (graphics failed)" if result.graphics_failed else "")
    return f"{name}  {result.seconds:.1f} s  {per_hour:.1f} min/hour  device={device}"


def _texts(words, kinds: tuple[str, ...], title: str, prefs: Prefs) -> dict[str, str]:
    texts = {}
    if "srt" in kinds:
        texts["srt"] = srt.render(captions.split_lines(words, prefs.line_length))
    if "md" in kinds:
        texts["md"] = markdown.render(title, markdown.paragraphs(words))
    return texts


def transcribe_file(src: Path, kinds: tuple[str, ...], tools: Tools, models: Path, home: Path, work: Path,
                    on_progress: Callable[[int], None] = lambda p: None,
                    on_cpu_fallback: Callable[[], None] = lambda: None, prefs: Prefs = Prefs(),
                    should_stop: Callable[[], bool] | None = None,
                    on_model: Callable[[str], None] = lambda name: None) -> dict[str, Path]:
    """kinds: ("srt",), ("md",) or ("srt", "md"). Returns the files written next to src."""
    present = {name: f for name, f in MAIN_MODELS.items() if (models / f).is_file()}
    if not present:
        raise ToolMissing(MODEL)
    if not (models / VAD).is_file():
        raise ToolMissing(VAD)
    outputs.check_writable(src.parent)  # before minutes of work, not after
    work.mkdir(parents=True, exist_ok=True)
    try:
        wav = work / "audio.wav"
        audio_seconds = to_wav(str(tools.ffmpeg), src, wav)
        results = {}
        comparing = len(present) > 1
        for name, model in present.items():
            if comparing:
                on_model(name)  # the progress toasts say which model is running
            # beam search (whisper-cli's default), or greedy when the owner chose "fast"
            settings = Settings(models / model, True, models / VAD, PROMPT, greedy=prefs.fast)
            results[name] = heard_words(tools, settings, wav, work, home, on_progress, on_cpu_fallback,
                                        should_stop, always_try_gpu=comparing)
        if not any(r.transcript.words for r in results.values()):
            raise NoSpeech()
        if len(results) == 1:
            only = next(iter(results.values()))
            return outputs.write_outputs(src, _texts(only.transcript.words, kinds, src.stem, prefs))
        # Comparison build: "<name> (q8).srt", "<name> (q5).srt"... and "<name> (model timing).txt".
        # write_outputs names files after the path it is given, so give it the name with the suffix.
        written = {}
        for name, result in results.items():
            out = outputs.write_outputs(src.with_name(f"{src.stem} ({name}){src.suffix}"),
                                        _texts(result.transcript.words, kinds, src.stem, prefs))
            written = written or out  # the first model's files go back to the caller
        timing = "\n".join(timing_line(name, r, audio_seconds) for name, r in results.items()) + "\n"
        outputs.write_outputs(src.with_name(f"{src.stem} (model timing){src.suffix}"), {"txt": timing})
        return written
    finally:
        shutil.rmtree(work, ignore_errors=True)


def arabic_reason(exc: BaseException) -> str:
    """Short Arabic text for the toast."""
    if isinstance(exc, NoAudio):
        return "لا يوجد صوت في الملف"
    if isinstance(exc, NoSpeech):
        return "لا يوجد كلام في الملف"
    if isinstance(exc, ScriptMismatch):
        return "السكربت ما يطابق الكلام في المقطع"
    if isinstance(exc, ScriptUnreadable):
        return "تعذّر قراءة ملف السكربت"
    if isinstance(exc, CannotWrite):
        return "لا يمكن الحفظ في هذا المجلد"
    if isinstance(exc, ToolMissing):
        return "البرنامج غير مكتمل، أعد التثبيت"
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC or any(s in str(exc) for s in NO_SPACE):
        return "المساحة على القرص لا تكفي"
    if isinstance(exc, WhisperFailed):
        return "تعذّر استخراج النص"
    return "خطأ غير متوقع"
