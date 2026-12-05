"""Double-clicking TextCaption.cmd in the unzipped package installs (or updates) the app."""

from pathlib import Path

import pytest

from textcaption import cli, paths


@pytest.fixture
def portable(tmp_path, monkeypatch):
    src = tmp_path / "Downloads" / "TextCaption"
    for f in ("python/pythonw.exe", "python/python.exe", "bin/ffmpeg.exe", "bin/whisper-cli.exe"):
        (src / f).parent.mkdir(parents=True, exist_ok=True)
        (src / f).write_bytes(b"bin")
    (src / "app").mkdir()
    (src / "app" / "run.py").write_text("# launcher", encoding="utf-8")
    target = tmp_path / "LocalAppData" / "Programs" / "TextCaption"
    monkeypatch.setattr(paths, "PORTABLE_SCRIPT", src / "app" / "run.py")
    monkeypatch.setenv("TEXTCAPTION_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TEXTCAPTION_INSTALL_DIR", str(target))
    calls, toasts = [], []
    monkeypatch.setattr(cli.shellmenu, "install", lambda launcher: calls.append(launcher))
    monkeypatch.setattr(cli.notify, "notify", lambda title, message, tag=None, open_folder=None: toasts.append(message))
    monkeypatch.setattr(cli, "_stop_processes_in", lambda folder: 0)
    return src, target, calls, toasts


@pytest.fixture(autouse=True)
def sendto_calls(monkeypatch):
    """The Send to shortcut needs Windows; record the calls instead."""
    calls = []
    monkeypatch.setattr(cli.sendto, "install", lambda launcher: calls.append(("install", launcher)))
    monkeypatch.setattr(cli.sendto, "uninstall", lambda: calls.append(("uninstall",)))
    return calls


def test_setup_adds_the_send_to_item(portable, sendto_calls):
    src, target, calls, toasts = portable
    assert cli.main([]) == 0
    assert sendto_calls == [("install", [target / "python" / "pythonw.exe", target / "app" / "run.py"])]


def test_uninstall_removes_the_send_to_item(portable, sendto_calls, monkeypatch):
    monkeypatch.setattr(cli.shellmenu, "uninstall", lambda: None)
    assert cli.main(["--uninstall"]) == 0
    assert ("uninstall",) in sendto_calls


def test_launcher_and_dirs_in_portable_mode(portable):
    src, *_ = portable
    assert paths.launcher() == [src / "python" / "pythonw.exe", src / "app" / "run.py"]
    assert paths.console_launcher() == [src / "python" / "python.exe", src / "app" / "run.py"]
    assert paths.bin_dir() == src / "bin"


def test_double_click_copies_itself_and_registers_menu(portable):
    src, target, calls, toasts = portable
    assert cli.main([]) == 0
    assert (target / "bin" / "whisper-cli.exe").read_bytes() == b"bin"
    assert calls == [[target / "python" / "pythonw.exe", target / "app" / "run.py"]]
    assert any(m.startswith("تم التثبيت") for m in toasts)


def test_setup_prints_every_step(portable, capsys):
    assert cli.main(["--setup"]) == 0
    out = capsys.readouterr().out
    assert "Installing to" in out and "Right-click menu ... done" in out and "Ready" in out


def test_update_replaces_old_files(portable):
    src, target, calls, toasts = portable
    (target / "bin").mkdir(parents=True)
    (target / "bin" / "whisper-cli.exe").write_bytes(b"old")
    (target / "old.txt").write_text("old version")
    assert cli.main([]) == 0
    assert (target / "bin" / "whisper-cli.exe").read_bytes() == b"bin"
    assert not (target / "old.txt").exists()


def test_update_closes_a_running_old_version_and_replaces_it(portable, monkeypatch):
    src, target, calls, toasts = portable
    target.mkdir(parents=True)
    (target / "old.txt").write_text("old version")
    stopped, attempts = [], []
    real_rename = cli._rename

    def rename_busy_once(a, b):
        attempts.append(a)
        if len(attempts) == 1:
            raise PermissionError("in use by the running old version")
        real_rename(a, b)

    monkeypatch.setattr(cli, "_rename", rename_busy_once)
    monkeypatch.setattr(cli, "_stop_processes_in", lambda folder: stopped.append(folder) or 1)
    monkeypatch.setattr(cli, "RENAME_RETRY_DELAY", 0)
    assert cli.main([]) == 0
    assert stopped == [target]
    assert not (target / "old.txt").exists() and (target / "app" / "run.py").exists()


def test_double_click_inside_install_dir_only_registers(portable, monkeypatch):
    src, target, calls, toasts = portable
    target.parent.mkdir(parents=True)
    src.rename(target)
    monkeypatch.setattr(paths, "PORTABLE_SCRIPT", target / "app" / "run.py")
    assert cli.main([]) == 0
    assert calls == [[target / "python" / "pythonw.exe", target / "app" / "run.py"]]


def test_copy_failure_is_reported(portable, monkeypatch):
    _, _, calls, toasts = portable

    def boom(*a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr(cli.shutil, "copytree", boom)
    assert cli.main([]) == 1
    assert calls == []
    assert any("تعذّر التثبيت" in m for m in toasts)


def test_powershell_query_for_processes_in_the_install_folder():
    query = cli._process_query(Path(r"C:\Users\x\AppData\Local\Programs\TextCaption"))
    assert query == (
        "Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith("
        r"'C:\Users\x\AppData\Local\Programs\TextCaption" "\\', "
        "[StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { $_.Id }"
    )


def test_powershell_query_escapes_quotes_in_folder_names():
    assert r"'C:\Users\O''Neil\TextCaption\'" in cli._process_query(Path(r"C:\Users\O'Neil\TextCaption"))


def test_install_forgets_a_gpu_failure(portable, tmp_path):
    from textcaption import gpustate
    gpustate.remember_failure(tmp_path / "home", "device lost")
    assert cli.main([]) == 0
    assert gpustate.gpu_allowed(tmp_path / "home")
