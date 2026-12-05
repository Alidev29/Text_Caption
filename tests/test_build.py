import importlib.util
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("build_portable", ROOT / "scripts" / "build_portable.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bp = _load()


def test_launcher_cmd_ascii_and_crlf():
    cmd = bp.LAUNCHER_CMD
    cmd.encode("ascii")
    assert "\r\n" in cmd and "\n" not in cmd.replace("\r\n", "")
    assert '"%~dp0python\\python.exe" "%~dp0app\\run.py" --setup' in cmd  # double-click: visible window
    assert "TEXTCAPTION_NO_PAUSE" in cmd


def test_launcher_cmd_never_passes_dropped_files():
    # the app is used from the right-click menu only; dropping files on the .cmd installs
    cmd = bp.LAUNCHER_CMD
    assert "%*" not in cmd and "%1" not in cmd
    assert '"%~dp0python\\pythonw.exe" "%~dp0app\\run.py" --uninstall' in cmd  # the one argument it takes


def test_every_bundled_python_package_is_pinned_with_a_hash():
    for name in ("requirements-windows.txt", "requirements-vc-runtime.txt"):
        lines = [l for l in (ROOT / "packaging" / name).read_text().splitlines() if l and not l.startswith("#")]
        assert lines
        for line in lines:
            assert "==" in line and "--hash=sha256:" in line, line


def test_wheels_are_installed_with_require_hashes(tmp_path, monkeypatch):
    cmds = []
    monkeypatch.setattr(bp.subprocess, "run", lambda cmd, check: cmds.append(cmd))
    monkeypatch.setattr(bp.shutil, "copytree", lambda *a, **k: None)
    (tmp_path / "app").mkdir()
    bp.install_app(tmp_path / "app")
    assert "--require-hashes" in cmds[0] and "--no-deps" in cmds[0]
    assert str(ROOT / "packaging" / "requirements-windows.txt") in cmds[0]
    assert "paths.PORTABLE_SCRIPT" in (tmp_path / "app" / "run.py").read_text()


def test_extracts_only_ffmpeg_exe_and_dlls(tmp_path):
    z = tmp_path / "ff.zip"
    with zipfile.ZipFile(z, "w") as w:
        for name in ("ffmpeg.exe", "ffprobe.exe", "ffplay.exe", "avcodec-62.dll"):
            w.writestr(f"ff/bin/{name}", "x")
        w.writestr("ff/doc/ffmpeg.html", "x")
        w.writestr("ff/LICENSE.txt", "lgpl")
    bp.extract_ffmpeg(z, tmp_path / "bin", tmp_path / "licenses")
    assert sorted(p.name for p in (tmp_path / "bin").iterdir()) == ["avcodec-62.dll", "ffmpeg.exe"]


def test_models_are_the_round_2_choice():
    from textcaption.transcribe import MODEL, VAD
    assert bp.MODELS[MODEL] == "turbo" and bp.MODELS[VAD] == "vad"


def test_zip_has_the_package_files_at_its_root(tmp_path):
    pkg = tmp_path / "TextCaption"
    (pkg / "app").mkdir(parents=True)
    (pkg / "TextCaption.cmd").write_text("x")
    (pkg / "app" / "run.py").write_text("x")
    bp.make_zip(pkg, tmp_path / "TextCaption-portable.zip")
    with zipfile.ZipFile(tmp_path / "TextCaption-portable.zip") as z:
        assert sorted(z.namelist()) == ["TextCaption.cmd", "app/run.py"]


def test_models_include_the_two_script_models():
    assert bp.MODELS["ggml-base-q8_0.bin"] == "base" and bp.MODELS["ggml-small-q8_0.bin"] == "small"


def test_the_comparison_build_carries_both_turbo_models():
    assert bp.MODELS["ggml-large-v3-turbo-q8_0.bin"] == "turbo"
    assert bp.MODELS["ggml-large-v3-turbo-q5_0.bin"] == "turbo_q5"
