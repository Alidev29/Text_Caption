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


def test_install_saves_an_english_named_link_then_renames_it(monkeypatch, tmp_path):
    # WScript.Shell may fail to save a shortcut under an Arabic name on a non-Arabic Windows
    import base64
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(sendto.sys, "platform", "win32")
    monkeypatch.setattr(sendto.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    seen = {}

    def fake_powershell(cmd, **kw):
        seen["cmd"] = cmd
        script = base64.b64decode(cmd[cmd.index("-EncodedCommand") + 1]).decode("utf-16-le")
        seen["script"] = script
        temp = sendto.shortcut_path().with_name(sendto.TEMP_NAME)
        assert temp.name.isascii() and f"'{temp}'" in script
        temp.write_bytes(b"lnk")
        return sendto.subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(sendto.subprocess, "run", fake_powershell)
    sendto.install([tmp_path / "python" / "pythonw.exe", tmp_path / "app" / "run.py"])
    assert sendto.shortcut_path().read_bytes() == b"lnk"
    assert not (sendto.shortcut_path().parent / sendto.TEMP_NAME).exists()
    assert "--script" in seen["script"]


def test_failed_powershell_is_reported_with_its_error(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(sendto.sys, "platform", "win32")
    monkeypatch.setattr(sendto.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    monkeypatch.setattr(sendto.subprocess, "run",
                        lambda cmd, **kw: sendto.subprocess.CompletedProcess(cmd, 1, "", "Unable to save shortcut"))
    with pytest.raises(OSError, match="Unable to save shortcut"):
        sendto.install([tmp_path / "pythonw.exe", tmp_path / "run.py"])
