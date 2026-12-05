"""Turn timed words into short caption lines that are easy to read on a phone."""

from dataclasses import replace

from textcaption.words import Line, Word

MAX_CHARS = 42      # characters per caption line
MAX_SECONDS = 6.0   # longest time one line stays on screen
PAUSE = 0.6         # a silence this long (seconds) always starts a new line
PUNCTUATION = ".!?,;:،؟؛…"

# Words that lead into what comes next: a line never ends with one (the owner's list).
# Arabic written without hamza (is_connector removes it before comparing); English in lower case.
CONNECTORS = frozenset({
    "او", "و", "لكن", "بس", "ثم", "عشان", "لان", "اذا", "لما", "حتى", "يعني", "مثل",
    "في", "من", "على", "الى", "عن", "مع", "بين", "هذا", "هذه", "اللي",
    "a", "an", "the", "and", "or", "but", "because", "if", "when", "than",
    "of", "to", "for", "with", "from", "at", "by", "about", "into", "which", "who",
})
_HAMZA = str.maketrans("أإآ", "ااا")


def is_connector(text: str) -> bool:
    """"أو", "إلى", "لأن،", "The" count; "وممكن", "مثلا", "in" don't (whole words only)."""
    return text.strip(PUNCTUATION).translate(_HAMZA).lower() in CONNECTORS


def _text(words: list[Word]) -> str:
    return " ".join(w.text for w in words)


def _line(words: list[Word]) -> Line:
    return Line(words[0].start, words[-1].end, _text(words))


def _close(current: list[Word], lines: list[Line]) -> list[Word]:
    """Add current as a line, minus its trailing connector words ("او", "لكن في"...),
    which are returned to start the next line. A line of connectors only stays as it is."""
    keep = len(current)
    while keep > 0 and is_connector(current[keep - 1].text):
        keep -= 1
    if keep == 0:
        keep = len(current)
    lines.append(_line(current[:keep]))
    return current[keep:]


def split_lines(words: list[Word]) -> list[Line]:
    lines: list[Line] = []
    current: list[Word] = []
    for word in words:
        if current and (
            word.start - current[-1].end >= PAUSE
            or len(_text(current + [word])) > MAX_CHARS
            or word.end - current[0].start > MAX_SECONDS
        ):
            current = _close(current, lines)  # moved words count toward the new line
        current.append(word)
        # End of a sentence or clause: break there once the line is at least half full.
        if word.text[-1] in PUNCTUATION and len(_text(current)) >= MAX_CHARS // 2:
            current = _close(current, lines)
    if current:
        lines.append(_line(current))
    # Word times can overlap slightly; a line must be gone before the next one shows.
    for i in range(len(lines) - 1):
        if lines[i].end > lines[i + 1].start:
            lines[i] = replace(lines[i], end=lines[i + 1].start)
    return lines
