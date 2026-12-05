"""Captions from the owner's script: their words, timed to their speech by a small fast model.

The test zip carries two small models; each one writes its own .srt, plus a file with how
long each took, so the owner can pick one. The release zip keeps that one model only.
"""

import logging
import re
import shutil
from pathlib import Path
from typing import Callable

from textcaption import outputs, srt
from textcaption.align import ScriptMismatch, align_report
from textcaption.audio import to_wav
from textcaption.captions import script_lines
from textcaption.prefs import Prefs
from textcaption.script import read_script, script_words
from textcaption.tools import ToolMissing, Tools
from textcaption.transcribe import VAD, NoSpeech, heard_words
from textcaption.whisper import RunResult, Settings

SCRIPT_MODELS = {"base": "ggml-base-q8_0.bin", "small": "ggml-small-q8_0.bin"}

log = logging.getLogger(__name__)


def _language(text: str) -> str:
    """"ar" for a mostly Arabic script: a small model left to guess may hear Persian or Urdu."""
    arabic = len(re.findall("[\u0600-\u06ff]", text))
    latin = len(re.findall("[A-Za-z]", text))
    return "ar" if arabic > latin else "auto"


def _timing_line(name: str, result: RunResult, audio_seconds: float, share: float) -> str:
    busy = result.seconds  # without whisper-cli's own timings, count the whole run
    if result.load_seconds is not None and result.total_seconds is not None:
        busy = result.total_seconds - result.load_seconds  # model loading left out, as in the comparison
    per_hour = busy / audio_seconds * 60 if audio_seconds > 0 else 0.0
    return (f"{name}  {result.seconds:.1f} s  {per_hour:.1f} min/hour  device={result.device}"
            f"  matched {share:.0%}")


def caption_from_script(media: Path, script_path: Path, tools: Tools, models: Path, home: Path, work: Path,
                        on_progress: Callable[[int], None] = lambda p: None,
                        on_cpu_fallback: Callable[[], None] = lambda: None, prefs: Prefs = Prefs(),
                        should_stop: Callable[[], bool] | None = None) -> list[Path]:
    """Write <media stem>.srt (or one per model, plus a timing file) and return the files written."""
    present = {name: models / f for name, f in SCRIPT_MODELS.items() if (models / f).is_file()}
    if not present or not (models / VAD).is_file():
        raise ToolMissing("script model")
    words = script_words(read_script(script_path))
    language = _language(" ".join(w.text for w in words))  # [notes] left out
    outputs.check_writable(media.parent)  # before any work, not after
    work.mkdir(parents=True, exist_ok=True)
    try:
        wav = work / "audio.wav"
        audio_seconds = to_wav(str(tools.ffmpeg), media, wav)
        texts, timing, mismatch = {}, [], None
        for name, model in present.items():
            # beam search (whisper-cli's default) unless "fast"; no prompt: the script is matched afterwards
            settings = Settings(model, True, models / VAD, language=language, greedy=prefs.fast)
            result = heard_words(tools, settings, wav, work, home, on_progress, on_cpu_fallback, should_stop)
            if not result.transcript.words:  # with two models, the other one may still hear speech
                timing.append(f"{name}  no speech")
                continue
            try:
                report = align_report(words, result.transcript.words)
            except ScriptMismatch as exc:  # with two models, the other one may still match
                log.warning("%s: %s", name, exc)
                timing.append(f"{name}  no match ({exc.matched_share:.0%})")
                mismatch = exc
                continue
            log.info("%s: %.0f%% of the script's longer words matched", name, report.matched_share * 100)
            texts[name] = srt.render(script_lines(report.timed, prefs.line_length))
            timing.append(_timing_line(name, result, audio_seconds, report.matched_share))
        if not texts:
            raise mismatch or NoSpeech()  # nothing heard by any model: say so, not "does not match"
        if len(present) == 1:
            return [outputs.write_outputs(media, {"srt": next(iter(texts.values()))})["srt"]]
        # Test zip: "<stem> (base).srt", "<stem> (small).srt" and "<stem> (script timing).txt".
        # write_outputs names files after the path it is given, so give it the name with the suffix.
        written = [outputs.write_outputs(media.with_name(f"{media.stem} ({name}){media.suffix}"),
                                         {"srt": srt_text})["srt"] for name, srt_text in texts.items()]
        timing_name = media.with_name(f"{media.stem} (script timing){media.suffix}")
        written.append(outputs.write_outputs(timing_name, {"txt": "\n".join(timing) + "\n"})["txt"])
        return written
    finally:
        shutil.rmtree(work, ignore_errors=True)
