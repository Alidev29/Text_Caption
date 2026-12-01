"""Turn timed words into short caption lines that are easy to read on a phone."""

from dataclasses import replace

from textcaption.words import Line, Word

MAX_CHARS = 42      # characters per caption line
MAX_SECONDS = 6.0   # longest time one line stays on screen
PAUSE = 0.6         # a silence this long (seconds) always starts a new line
PUNCTUATION = ".!?,;:،؟؛…"


def _text(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


def _line(words: list[Word]) -> Line:
    return Line(words[0].start, words[-1].end, _text(words))


def split_lines(words: list[Word]) -> list[Line]:
    lines: list[Line] = []
    current: list[Word] = []
    for word in words:
        if current and (
            word.start - current[-1].end >= PAUSE
            or len(_text(current + [word])) > MAX_CHARS
            or word.end - current[0].start > MAX_SECONDS
        ):
            lines.append(_line(current))
            current = []
        current.append(word)
        # End of a sentence or clause: break there once the line is at least half full.
        if word.text[-1] in PUNCTUATION and len(_text(current)) >= MAX_CHARS // 2:
            lines.append(_line(current))
            current = []
    if current:
        lines.append(_line(current))
    # Word times can overlap slightly; a line must be gone before the next one shows.
    for i in range(len(lines) - 1):
        if lines[i].end > lines[i + 1].start:
            lines[i] = replace(lines[i], end=lines[i + 1].start)
    return lines
