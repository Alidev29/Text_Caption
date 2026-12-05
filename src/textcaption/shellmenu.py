"""Explorer right-click submenu, registered per user (HKCU, no admin rights)."""

import sys
from dataclasses import dataclass
from pathlib import Path

from textcaption.formats import SUPPORTED_EXTS

BASE = r"Software\Classes\SystemFileAssociations\{ext}\shell\TextCaption"
FOLDER_BASE = r"Software\Classes\Directory\shell\TextCaption"  # right-click a folder
LINK_KEY = r"Software\Classes\textcaption-open"  # clicking the done toast (notify.LINK)
MENU_TITLE = "استخراج النص"
# (value of --output, label) in menu order; all three take the same time, only the files differ
ITEMS = [("srt", "كابشن (srt)"), ("md", "نص للقراءة (md)"), ("both", "الاثنين")]


@dataclass(frozen=True)
class RegValue:
    key: str  # relative to HKEY_CURRENT_USER
    name: str  # "" = the key's default value
    value: str


def _launcher_list(launcher: Path | list[Path]) -> list[Path]:
    return [Path(launcher)] if isinstance(launcher, (str, Path)) else [Path(p) for p in launcher]


def menu_entries(launcher: Path | list[Path]) -> list[RegValue]:
    """launcher: [pythonw.exe, run.py] of the portable package."""
    parts = _launcher_list(launcher)
    exe = parts[0]
    prefix = " ".join(f'"{p}"' for p in parts)
    entries = []
    for ext in sorted(SUPPORTED_EXTS):
        base = BASE.format(ext=ext)
        entries += _submenu(base, exe, prefix)
        entries += _command_item(base, len(ITEMS) + 1, "settings", "الإعدادات", f"{prefix} --settings")
        entries += _command_item(base, len(ITEMS) + 2, "stop", "إيقاف", f"{prefix} --stop")
    entries += _submenu(FOLDER_BASE, exe, prefix)  # "%1" is then the folder
    entries += _command_item(FOLDER_BASE, len(ITEMS) + 1, "settings", "الإعدادات", f"{prefix} --settings")
    entries += _command_item(FOLDER_BASE, len(ITEMS) + 2, "stop", "إيقاف", f"{prefix} --stop")
    entries += [
        RegValue(LINK_KEY, "", "URL:Text Caption"),
        RegValue(LINK_KEY, "URL Protocol", ""),  # makes it a link type Windows can launch
        RegValue(LINK_KEY + "\\shell\\open\\command", "", f'{prefix} --open "%1"'),
    ]
    return entries


def _command_item(base: str, number: int, key: str, label: str, command: str) -> list[RegValue]:
    item = f"{base}\\shell\\{number}{key}"  # the number keeps Explorer's order
    return [RegValue(item, "MUIVerb", label), RegValue(item + "\\command", "", command)]


def _submenu(base: str, exe: Path, prefix: str) -> list[RegValue]:
    """استخراج النص ▸ the three choices, under one registry key."""
    entries = [
        RegValue(base, "MUIVerb", MENU_TITLE),
        RegValue(base, "SubCommands", ""),
        RegValue(base, "Icon", f"{exe},0"),
    ]
    for i, (output, label) in enumerate(ITEMS):
        item = f"{base}\\shell\\{i + 1}{output}"  # the number keeps Explorer's order
        entries += [
            RegValue(item, "MUIVerb", label),
            RegValue(item + "\\command", "", f'{prefix} --output {output} "%1"'),
        ]
    return entries


def _require_windows():
    if sys.platform != "win32":
        raise OSError("Windows only")


def install(launcher: Path | list[Path]) -> None:
    _require_windows()
    import winreg

    uninstall()
    for e in menu_entries(launcher):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, e.key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, e.name or None, 0, winreg.REG_SZ, e.value)


def _delete_tree(winreg, root, key: str) -> None:
    try:
        with winreg.OpenKey(root, key, 0, winreg.KEY_READ) as k:
            children = []
            i = 0
            while True:
                try:
                    children.append(winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
    except FileNotFoundError:
        return
    for child in children:
        _delete_tree(winreg, root, f"{key}\\{child}")
    winreg.DeleteKey(root, key)


def uninstall() -> None:
    _require_windows()
    import winreg

    for ext in SUPPORTED_EXTS:
        _delete_tree(winreg, winreg.HKEY_CURRENT_USER, BASE.format(ext=ext))
    _delete_tree(winreg, winreg.HKEY_CURRENT_USER, FOLDER_BASE)
    _delete_tree(winreg, winreg.HKEY_CURRENT_USER, LINK_KEY)
