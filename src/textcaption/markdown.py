"""Readable text: paragraphs, each starting with the time it is spoken at."""

from textcaption.captions import PUNCTUATION
from textcaption.words import Paragraph, Word

PARAGRAPH_PAUSE = 2.0       # a silence this long (seconds) starts a new paragraph
MAX_PARAGRAPH_CHARS = 600   # past this, a paragraph ends at the next punctuation
NO_SPEECH = "(no speech found)"


def paragraphs(words: list[Word]) -> list[Paragraph]:
    result: list[Paragraph] = []
    current: list[Word] = []

    def close() -> None:
        if current:
            result.append(Paragraph(current[0].start, " ".join(w.text for w in current)))
            current.clear()

    for word in words:
        if current:
            long_pause = word.start - current[-1].end >= PARAGRAPH_PAUSE
            too_long = sum(len(w.text) + 1 for w in current) > MAX_PARAGRAPH_CHARS
            if long_pause or (too_long and current[-1].text[-1] in PUNCTUATION):
                close()
        current.append(word)
    close()
    return result


def clock(seconds: float) -> str:
    """mm:ss, or h:mm:ss from one hour on."""
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def render(title: str, paras: list[Paragraph]) -> str:
    if not paras:
        return f"# {title}\n\n{NO_SPEECH}\n"
    return f"# {title}\n\n" + "".join(f"[{clock(p.start)}] {p.text}\n\n" for p in paras)
