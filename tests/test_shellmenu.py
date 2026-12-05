import os
import sys
from pathlib import Path

import pytest

from textcaption import cli
from textcaption.formats import SUPPORTED_EXTS
from textcaption.shellmenu import BASE, FOLDER_BASE, MENU_TITLE, install, menu_entries, uninstall

LAUNCHER = [Path(r"C:\P\python\pythonw.exe"), Path(r"C:\P\app\run.py")]


def _values(entries, key, name=""):
    return [e.value for e in entries if e.key == key and e.name == name]


def test_submenu_items_in_order_with_their_output():
    entries = menu_entries(LAUNCHER)
    base = BASE.format(ext=".mp4")
    labels = [e.value for e in entries if e.key.startswith(base + "\\shell\\") and e.name == "MUIVerb"]
    assert labels == ["كابشن (srt)", "نص للقراءة (md)", "الاثنين", "الإعدادات", "إيقاف"]
    assert _values(entries, base + r"\shell\4settings\command") == [
        r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --settings'
    ]
    assert _values(entries, base + r"\shell\2md\command") == [
        r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --output md "%1"'
    ]
    assert _values(entries, base, "SubCommands") == [""]
    assert _values(entries, base, "Icon") == [r"C:\P\python\pythonw.exe,0"]


def test_menu_covers_every_extension():
    keys = [e.key for e in menu_entries(LAUNCHER) if e.name == "MUIVerb" and e.value == MENU_TITLE]
    assert MENU_TITLE == "استخراج النص"
    assert sorted(keys) == sorted([BASE.format(ext=ext) for ext in SUPPORTED_EXTS] + [FOLDER_BASE])


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_install_is_windows_only():
    with pytest.raises(OSError, match="Windows only"):
        install(LAUNCHER)


def test_cli_install_from_source_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("TEXTCAPTION_HOME", str(tmp_path))
    monkeypatch.setattr(cli.paths, "PORTABLE_SCRIPT", None)
    assert cli.main(["--install"]) == 2


@pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("TEXTCAPTION_REGISTRY_TEST"),
    reason="writes HKCU; runs on Windows CI only (TEXTCAPTION_REGISTRY_TEST=1)",
)
def test_install_uninstall_roundtrip_in_registry():
    import winreg

    install(LAUNCHER)
    key = BASE.format(ext=".wav") + r"\shell\3both\command"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        assert winreg.QueryValueEx(k, None)[0] == r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --output both "%1"'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, FOLDER_BASE + r"\shell\1srt\command") as k:
        assert winreg.QueryValueEx(k, None)[0].endswith('--output srt "%1"')
    uninstall()
    with pytest.raises(FileNotFoundError):
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, FOLDER_BASE)
    with pytest.raises(FileNotFoundError):
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE.format(ext=".wav"))
    uninstall()  # second uninstall is a no-op


def test_folders_get_the_same_three_choices():
    entries = menu_entries(LAUNCHER)
    labels = [e.value for e in entries if e.key.startswith(FOLDER_BASE + "\\shell\\") and e.name == "MUIVerb"]
    assert FOLDER_BASE == r"Software\Classes\Directory\shell\TextCaption"
    assert labels == ["كابشن (srt)", "نص للقراءة (md)", "الاثنين", "الإعدادات", "إيقاف"]
    assert _values(entries, FOLDER_BASE + r"\shell\1srt\command") == [
        r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --output srt "%1"'
    ]


def test_stop_item_at_the_end_of_both_menus():
    entries = menu_entries(LAUNCHER)
    for base in (BASE.format(ext=".mp4"), FOLDER_BASE):
        labels = [e.value for e in entries if e.key.startswith(base + "\\shell\\") and e.name == "MUIVerb"]
        assert labels[-1] == "إيقاف"
        stop = [e.value for e in entries if e.key.startswith(base + "\\shell\\") and e.key.endswith("stop\\command")]
        assert stop == [r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --stop']


def test_our_link_type_is_registered_to_open_folders():
    entries = menu_entries(LAUNCHER)
    key = r"Software\Classes\textcaption-open"
    assert _values(entries, key, "URL Protocol") == [""]
    assert _values(entries, key + r"\shell\open\command") == [
        r'"C:\P\python\pythonw.exe" "C:\P\app\run.py" --open "%1"'
    ]
