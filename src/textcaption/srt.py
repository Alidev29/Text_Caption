"""SubRip (.srt) caption text, the format CapCut imports."""

from textcaption.words import Line


def timestamp(seconds: float) -> str:
    """Seconds as HH:MM:SS,mmm (negative times become 0)."""
    ms = max(0, round(seconds * 1000))
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def render(lines: list[Line], bom: bool = False) -> str:
    """Numbered caption blocks separated by a blank line; bom adds a UTF-8 byte order mark."""
    blocks = [
        f"{n}\n{timestamp(line.start)} --> {timestamp(line.end)}\n{line.text}\n"
        for n, line in enumerate(lines, start=1)
    ]
    return ("﻿" if bom else "") + "\n".join(blocks)
