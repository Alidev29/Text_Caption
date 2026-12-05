"""The owner's settings: settings.txt in the app's data folder, opened from the menu (الإعدادات)."""

import logging
from dataclasses import dataclass, fields
from pathlib import Path

from textcaption.script import read_script

log = logging.getLogger(__name__)

FILE_NAME = "settings.txt"
MIN_LINE, MAX_LINE = 20, 80

DEFAULTS_TEXT = """\
# إعدادات Text Caption — عدّل القيمة بعد علامة = واحفظ الملف (Ctrl+S).
# التعديل يطبّق على الملف اللي بعده.

# طول سطر الكابشن بالحروف: 42 للفيديو العرضي، وحوالي 30 للفيديو الطولي (الجوال). من 20 إلى 80.
line_length = 42

# سريع: نعم = أسرع بحوالي 10% لكن الدقة أقل شوي. لا = أدق.
fast = لا
"""

_YES = {"نعم", "yes", "true", "1"}
_NO = {"لا", "no", "false", "0"}


@dataclass(frozen=True)
class Prefs:
    line_length: int = 42
    fast: bool = False


def ensure_file(home: Path) -> Path:
    """settings.txt with the defaults, written only if it does not exist yet."""
    path = Path(home) / FILE_NAME
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULTS_TEXT, encoding="utf-8")
    return path


def _value(name: str, raw: str):
    if name == "line_length":
        number = int(raw)  # ValueError if not a number
        kept = min(MAX_LINE, max(MIN_LINE, number))
        if kept != number:
            log.warning("settings.txt: line_length = %s is outside %s-%s; using %s", number, MIN_LINE, MAX_LINE, kept)
        return kept
    if raw.lower() in _YES:
        return True
    if raw.lower() in _NO:
        return False
    raise ValueError(raw)


def load(home: Path) -> Prefs:
    """The settings, or the defaults for anything missing or wrong (noted in the log)."""
    try:
        text = read_script(Path(home) / FILE_NAME)  # whatever Notepad saved it as (UTF-8, Unicode, ANSI)
    except OSError:
        return Prefs()
    known = {f.name for f in fields(Prefs)}
    values = {}
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()  # comments may also follow a value
        if "=" not in line:
            continue
        name, raw = (part.strip() for part in line.split("=", 1))
        name = name.lower()  # "Line_Length" too
        if name not in known:
            continue
        try:
            values[name] = _value(name, raw)
        except ValueError:
            log.warning("settings.txt: %s = %r is not valid; using the default", name, raw)
    return Prefs(**values)
