"""Write <name>.srt / <name>.md next to the original: never over an existing file, never half-written."""

import errno
from pathlib import Path

from textcaption.jobqueue import _replace

CHECK_FILE = "~textcaption-check.tmp"


class CannotWrite(Exception):
    """The folder next to the original can't be written (read-only, or blocked by Windows security)."""


def check_writable(folder: Path) -> None:
    """Fail now, not after minutes of transcription, if nothing can be saved in folder."""
    probe = folder / CHECK_FILE
    try:
        open(probe, "wb").close()
        probe.unlink()
    except OSError as exc:
        if exc.errno == errno.ENOSPC:
            raise  # "disk full" has its own message
        raise CannotWrite(str(folder)) from exc


def output_paths(src: Path, kinds: tuple[str, ...]) -> dict[str, Path]:
    """{"srt": <stem>.srt, ...}; "<stem> (2)", "(3)"... if any wanted name is taken (same number for all)."""
    def names(suffix: str) -> dict[str, Path]:
        return {kind: src.with_name(f"{src.stem}{suffix}.{kind}") for kind in kinds}

    candidate, n = names(""), 2
    while any(p.exists() for p in candidate.values()):
        candidate, n = names(f" ({n})"), n + 1
    return candidate


def _partial(final: Path) -> Path:
    return final.with_name(f"~{final.name}.partial")


def write_outputs(src: Path, texts: dict[str, str]) -> dict[str, Path]:
    """texts: {"srt": ..., "md": ...} (either or both). Returns the paths written."""
    first = output_paths(src, tuple(texts))
    partials = {kind: _partial(path) for kind, path in first.items()}
    try:
        for kind, text in texts.items():
            # UTF-8 without BOM and "\n" line ends (CapCut showed Arabic right this way)
            partials[kind].write_text(text, encoding="utf-8", newline="\n")
        final = output_paths(src, tuple(texts))  # checked again: a file may have appeared meanwhile
        for kind in texts:
            _replace(partials[kind], final[kind])  # retries while OneDrive/antivirus holds the file
        return final
    finally:
        for p in partials.values():
            p.unlink(missing_ok=True)


def remove_partials(src: Path) -> None:
    """Delete half-written outputs of src left by a job that was killed (update, logoff, power loss)."""
    head = f"~{src.stem}"  # not glob(): "[" in a file name would be read as a pattern
    for f in src.parent.iterdir():
        rest = f.name[len(head):]
        if f.name.startswith(head) and f.name.endswith(".partial") and rest[:1] in (".", " "):
            f.unlink(missing_ok=True)  # "~clip.srt.partial", "~clip (2).md.partial"
