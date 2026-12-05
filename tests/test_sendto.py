import sys
from pathlib import Path

import pytest

from textcaption import sendto


def test_shortcut_lives_in_the_users_send_to_folder(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert sendto.shortcut_path() == tmp_path / "Microsoft" / "Windows" / "SendTo" / "كابشن من سكربت.lnk"


def test_powershell_command_quotes_arabic_names_and_apostrophes():
    cmd = sendto.ps_command(Path(r"C:\Users\O'Neil\TC\python\pythonw.exe"), r'"C:\TC\app\run.py" --script',
                            Path(r"C:\Users\O'Neil\SendTo\كابشن من سكربت.lnk"))
    assert "CreateShortcut('C:\\Users\\O''Neil\\SendTo\\كابشن من سكربت.lnk')" in cmd
    assert "TargetPath = 'C:\\Users\\O''Neil\\TC\\python\\pythonw.exe'" in cmd
    assert "Arguments = '\"C:\\TC\\app\\run.py\" --script'" in cmd and cmd.endswith("$s.Save()")


@pytest.mark.skipif(sys.platform == "win32", reason="non-Windows behaviour")
def test_install_is_windows_only():
    with pytest.raises(OSError, match="Windows only"):
        sendto.install([Path("pythonw.exe"), Path("run.py")])


def test_uninstall_removes_the_shortcut(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    link = sendto.shortcut_path()
    link.parent.mkdir(parents=True)
    link.write_bytes(b"lnk")
    sendto.uninstall()
    assert not link.exists()
    sendto.uninstall()  # nothing to remove: no error
