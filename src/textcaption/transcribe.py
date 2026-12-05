"""One file → its .srt and/or .md: audio out with ffmpeg, words from whisper-cli, then the text files.

The graphics chip is tried first. If whisper-cli fails on it, the same file is redone on the CPU
and the failure is remembered (gpustate), so the next files don't wait for it to fail again.
"""

import errno
import logging
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Callable

from textcaption import captions, gpustate, markdown, outputs, srt
from textcaption.align import ScriptMismatch
from textcaption.audio import NoAudio, to_wav
from textcaption.outputs import CannotWrite
from textcaption.prefs import Prefs
from textcaption.script import ScriptUnreadable
from textcaption.tools import ToolMissing, Tools
from textcaption.whisper import RunResult, Settings, Stopped, WhisperFailed, run

log = logging.getLogger(__name__)

# The owner's choice from comparison round 2 (run C): turbo, beam search, this prompt.
MODEL = "ggml-large-v3-turbo-q8_0.bin"
VAD = "ggml-silero-v5.1.2.bin"
# Whisper copies the style of its prompt: Gulf Arabic with English words kept in Latin letters.
PROMPT = "هذا تسجيل باللهجة الخليجية، وفيه أحيانًا كلمات إنجليزية، مثل: meeting و project و deadline."


# How ffmpeg says "disk full" on Linux and on Windows.
NO_SPACE = ("No space left", "There is not enough space")


class NoSpeech(Exception):
    """Whisper found no words (silence or music only)."""


def heard_words(tools: Tools, settings: Settings, wav: Path, work: Path, home: Path,
           on_progress: Callable[[int], None], on_cpu_fallback: Callable[[], None],
           should_stop: Callable[[], bool] | None = None) -> RunResult:
    gpu_error = None
    if gpustate.gpu_allowed(home):
        try:
            return run(tools.whisper_cli, settings, wav, work, on_progress=on_progress, should_stop=should_stop)
        except WhisperFailed as exc:
            log.warning("graphics chip failed, redoing on the CPU: %s", exc)
            gpu_error = str(exc)
            on_cpu_fallback()
    result = run(tools.whisper_cli, replace(settings, gpu=False), wav, work, on_progress=on_progress,
                 should_stop=should_stop)
    if gpu_error:  # only now is it clear the graphics chip was the problem
        gpustate.remember_failure(home, gpu_error)
    return result


def transcribe_file(src: Path, kinds: tuple[str, ...], tools: Tools, models: Path, home: Path, work: Path,
                    on_progress: Callable[[int], None] = lambda p: None,
                    on_cpu_fallback: Callable[[], None] = lambda: None, prefs: Prefs = Prefs(),
                    should_stop: Callable[[], bool] | None = None) -> dict[str, Path]:
    """kinds: ("srt",), ("md",) or ("srt", "md"). Returns the files written next to src."""
    for name in (MODEL, VAD):
        if not (models / name).is_file():
            raise ToolMissing(name)
    outputs.check_writable(src.parent)  # before minutes of work, not after
    work.mkdir(parents=True, exist_ok=True)
    try:
        wav = work / "audio.wav"
        to_wav(str(tools.ffmpeg), src, wav)
        # beam search (whisper-cli's default), or greedy when the owner chose "fast"
        settings = Settings(models / MODEL, True, models / VAD, PROMPT, greedy=prefs.fast)
        words = heard_words(tools, settings, wav, work, home, on_progress, on_cpu_fallback,
                            should_stop).transcript.words
        if not words:
            raise NoSpeech()
        texts = {}
        if "srt" in kinds:
            texts["srt"] = srt.render(captions.split_lines(words, prefs.line_length))
        if "md" in kinds:
            texts["md"] = markdown.render(src.stem, markdown.paragraphs(words))
        return outputs.write_outputs(src, texts)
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
