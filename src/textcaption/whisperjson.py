"""Read the JSON that whisper-cli writes with -oj -ml 1 -sow (one segment per word)."""

import json
import re
from dataclasses import dataclass, field, replace

from textcaption.words import Word

# Whole-segment tags that are not speech: [BLANK_AUDIO], [Music], (music), [_TT_50]...
_TAG = re.compile(r"^(\[.*\]|\(.*\))$")
_PUNCTUATION_START = re.compile(r"^[^\w\s]", re.UNICODE)


@dataclass
class Transcript:
    language: str
    words: list[Word] = field(default_factory=list)


def parse(data: bytes) -> Transcript:
    # whisper.cpp can cut a multi-byte letter at a token edge; one bad character
    # must not lose the whole file, so broken bytes become U+FFFD.
    # strict=False: whisper.cpp does not escape control characters (e.g. a tab) inside words.
    doc = json.loads(data.decode("utf-8", errors="replace"), strict=False)
    words: list[Word] = []
    for seg in doc.get("transcription", []):
        raw = seg.get("text", "")
        text = raw.strip()
        if not text or _TAG.match(text):
            continue
        start = seg["offsets"]["from"] / 1000
        end = seg["offsets"]["to"] / 1000
        # Punctuation written without a leading space belongs to the word before it.
        if words and not raw.startswith(" ") and _PUNCTUATION_START.match(text):
            words[-1] = replace(words[-1], text=words[-1].text + text, end=end)
            continue
        words.append(Word(start, end, text))
    return Transcript(doc.get("result", {}).get("language", ""), words)
