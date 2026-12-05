"""The owner's script (.txt): read it whatever Notepad saved it as, and split it into words."""

import re
from dataclasses import dataclass
from pathlib import Path

from textcaption.formats import SUPPORTED_EXTS

_NOTE = re.compile(r"\[[^\]]*\]")       # [notes] are not said, so never captioned (owner)
_PARAGRAPH = re.compile(r"\n\s*\n")     # a blank line (or more) starts a new paragraph


@dataclass(frozen=True)
class ScriptWord:
    text: str
    paragraph: int  # counts from 0


class ScriptUnreadable(OSError):
    """The script file could not be read (missing, a folder, locked...)."""


class WrongSelection(Exception):
    """Not exactly one audio/video file and one .txt script."""


def read_script(path: Path) -> str:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise ScriptUnreadable(str(path)) from exc
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16 with a BOM: Notepad's "Unicode"
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")  # UTF-8, with or without a BOM
    except UnicodeDecodeError:
        return data.decode("cp1256")     # Notepad's "ANSI" on an Arabic Windows


def script_words(text: str) -> list[ScriptWord]:
    text = _NOTE.sub(" ", text.replace("\r\n", "\n"))
    return [ScriptWord(word, i)
            for i, paragraph in enumerate(p for p in _PARAGRAPH.split(text) if p.strip())
            for word in paragraph.split()]


def pick_pair(paths: list[Path]) -> tuple[Path, Path]:
    """(media, script) from the files sent together; WrongSelection otherwise."""
    paths = [Path(p).resolve() for p in paths]  # Explorer may pass short 8.3 names ("VIDEO~1.WEB")
    media = [p for p in paths if p.suffix.lower() in SUPPORTED_EXTS]
    scripts = [p for p in paths if p.suffix.lower() == ".txt"]
    if len(paths) != 2 or len(media) != 1 or len(scripts) != 1:
        raise WrongSelection([str(p) for p in paths])
    return media[0], scripts[0]
