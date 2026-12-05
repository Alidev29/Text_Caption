"""Turn timed words into short caption lines that are easy to read on a phone."""

import re
from dataclasses import replace

from textcaption.script import ScriptWord
from textcaption.words import Line, Word

MAX_CHARS = 42      # characters per caption line (the default; settings.txt can change it)
MAX_SECONDS = 6.0   # longest time one line stays on screen
PAUSE = 0.6         # a silence this long (seconds) always starts a new line
PUNCTUATION = ".!?,;:،؟؛…"
SENTENCE_END = ".!?؟…"  # a word ending with one of these closes a sentence: it never leads on

# Words that lead into what comes next: a line never ends with one (the owner's list).
# Arabic written without hamza (is_connector removes it before comparing); English in lower case.
CONNECTORS = frozenset({
    "او", "و", "لكن", "بس", "ثم", "عشان", "لان", "اذا", "لما", "حتى", "يعني", "مثل",
    "في", "من", "على", "الى", "عن", "مع", "بين", "هذا", "هذه", "اللي",
    "a", "an", "the", "and", "or", "but", "because", "if", "when", "than",
    "of", "to", "for", "with", "from", "at", "by", "about", "into", "which", "who",
})
_HAMZA = str.maketrans("أإآ", "ااا")
_MARKS = re.compile("[\u064b-\u0652\u0670\u0640]")  # diacritics and tatweel: "فِي", "لـكن"


def is_connector(text: str) -> bool:
    """"أو", "إلى", "لأن،", "The" count; "وممكن", "مثلا", "in", "من؟" don't (whole words only)."""
    if text.endswith(tuple(SENTENCE_END)):
        return False
    return _MARKS.sub("", text.strip(PUNCTUATION)).translate(_HAMZA).lower() in CONNECTORS


def _text(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


def _line(words: list[Word]) -> Line:
    return Line(words[0].start, words[-1].end, _text(words))


def _fits(line: list[Word], word: Word, max_chars: int = MAX_CHARS) -> bool:
    """Can word join line? Not after a silence, not past 42 characters or 6 seconds."""
    return (word.start - line[-1].end < PAUSE
            and len(_text(line + [word])) <= max_chars
            and word.end - line[0].start <= MAX_SECONDS)


def _close(current: list[Word], nxt: Word, lines: list[Line], max_chars: int = MAX_CHARS) -> list[Word]:
    """Add current as a line, minus its trailing connector words ("او", "لكن في"...), which
    start the next line together with nxt. They stay put if the line is connectors only, or
    if they could not sit with nxt (a silence between them, or too long)."""
    keep = len(current)
    while keep > 0 and is_connector(current[keep - 1].text):
        keep -= 1
    if keep == 0 or (keep < len(current) and not _fits(current[keep:], nxt, max_chars)):
        keep = len(current)
    lines.append(_line(current[:keep]))
    return current[keep:]


def split_lines(words: list[Word], max_chars: int = MAX_CHARS) -> list[Line]:
    lines: list[Line] = []
    current: list[Word] = []
    for word in words:
        # After the end of a sentence or clause, break once the line is at least half full.
        after_punctuation = bool(current) and current[-1].text[-1] in PUNCTUATION \
            and len(_text(current)) >= max_chars // 2
        if current and (after_punctuation or not _fits(current, word, max_chars)):
            current = _close(current, word, lines, max_chars)  # moved words count toward the new line
        current.append(word)
    if current:
        lines.append(_line(current))
    return _no_overlap(lines)


def _no_overlap(lines: list[Line]) -> list[Line]:
    # Word times can overlap slightly; a line must be gone before the next one shows.
    for i in range(len(lines) - 1):
        if lines[i].end > lines[i + 1].start:
            lines[i] = replace(lines[i], end=lines[i + 1].start)
    return lines


def script_lines(timed: list[tuple[ScriptWord, Word]], max_chars: int = MAX_CHARS) -> list[Line]:
    """Lines from the timed script: the usual rules, and each script paragraph starts a new line."""
    lines: list[Line] = []
    paragraph: list[Word] = []
    for i, (sw, word) in enumerate(timed):
        if paragraph and sw.paragraph != timed[i - 1][0].paragraph:
            lines += split_lines(paragraph, max_chars)
            paragraph = []
        paragraph.append(word)
    if paragraph:
        lines += split_lines(paragraph, max_chars)
    return _no_overlap(lines)
