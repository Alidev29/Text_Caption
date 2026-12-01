import shutil
import subprocess

import pytest


@pytest.fixture
def ffmpeg():
    """Real ffmpeg from PATH; skips the test if it is missing."""
    path = shutil.which("ffmpeg")
    if not path:
        pytest.skip("ffmpeg not on PATH")
    return path


def make_media(ffmpeg, dst, *inputs_and_options):
    """Run ffmpeg to generate a test clip (lavfi sources) at dst."""
    subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    *inputs_and_options, str(dst)], check=True)
    return dst


@pytest.fixture
def fake_whisper(tmp_path_factory, monkeypatch):
    """Path of a program that behaves like whisper-cli (see fake_whisper.py)."""
    import sys
    from pathlib import Path

    here = Path(__file__).parent
    folder = tmp_path_factory.mktemp("fakebin")
    if sys.platform == "win32":
        exe = folder / "whisper-cli.cmd"
        exe.write_text(f'@"{sys.executable}" "{here / "fake_whisper.py"}" %*\n', encoding="utf-8")
    else:
        exe = folder / "whisper-cli"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{here / "fake_whisper.py"}" "$@"\n')
        exe.chmod(0o755)
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(here / "data" / "whisper_mixed.json"))
    monkeypatch.delenv("FAKE_WHISPER_FAIL", raising=False)
    return exe
