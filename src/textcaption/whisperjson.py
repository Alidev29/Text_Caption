"""Read the JSON that whisper-cli writes with -oj -ml 1 -sow (one segment per word)."""

import json
import re
from dataclasses import dataclass, field, replace

from textcaption.words import Word

# Whole-segment tags that are not speech: [BLANK_AUDIO], [Music], (music), [_TT_50]...
_TAG = re.compile(r"^(\[.*\]|\(.*\))$")
_PUNCTUATION_START = re.compile(r"^[^\w\s]", re.UNICODE)
_MUSIC = re.compile(r"^[♪♫\s]+$")
# With one segment per word, "[Music playing]" arrives as "[Music" + "playing]".
_CLOSERS = {"[": "]", "(": ")"}
_TRAILING = ".,!?;:،؟؛…"  # punctuation whisper may put after a closing bracket: "playing]."
MAX_TAG_SEGMENTS = 5  # a stray "[" in speech must not swallow the rest of the file


@dataclass
class Transcript:
    language: str
    words: list[Word] = field(default_factory=list)


def parse(data: bytes) -> Transcript:
    # whisper.cpp can cut a multi-byte letter at a token edge; one bad character
    # must not lose the whole file, so broken bytes become U+FFFD.
    # strict=False: whisper.cpp does not escape control characters (e.g. a tab) inside words.
    doc = json.loads(data.decode("utf-8", errors="replace"), strict=False)
    return parse_segments(doc.get("transcription", []), doc.get("result", {}).get("language", ""))


def parse_segments(segments: list[dict], language: str = "") -> Transcript:
    """Words from segments shaped like the JSON's: {"text": ..., "offsets": {"from": ms, "to": ms}}.
    The same shape comes from whisper-cli's live output (whisper.segment_from_line)."""
    words: list[Word] = []
    closer, dropped = None, 0  # inside a tag split over several segments
    for seg in segments:
        raw = seg.get("text", "")
        text = raw.strip()
        if closer:
            dropped += 1
            if text.rstrip(_TRAILING).endswith(closer) or dropped >= MAX_TAG_SEGMENTS:
                closer = None
            continue
        if text[:1] in _CLOSERS:
            if not text.rstrip(_TRAILING).endswith(_CLOSERS[text[0]]):
                closer, dropped = _CLOSERS[text[0]], 1  # a tag that goes on in the next segments
            continue  # "[Music]." in one segment: drop just this one
        if not text or _TAG.match(text) or _MUSIC.match(text):
            continue
        start = seg["offsets"]["from"] / 1000
        end = seg["offsets"]["to"] / 1000
        # Punctuation written without a leading space belongs to the word before it.
        if words and not raw.startswith(" ") and _PUNCTUATION_START.match(text):
            words[-1] = replace(words[-1], text=words[-1].text + text, end=end)
            continue
        words.append(Word(start, end, text))
    return Transcript(language, words)
