import pytest

from textcaption.tools import EXE, ToolMissing, find_tools


def _touch(folder, name):
    path = folder / f"{name}{EXE}"
    path.write_bytes(b"")
    return path


def test_bundled_tools_are_found(tmp_path, monkeypatch):
    monkeypatch.delenv("TEXTCAPTION_WHISPER_CLI", raising=False)
    ff, wc = _touch(tmp_path, "ffmpeg"), _touch(tmp_path, "whisper-cli")
    tools = find_tools(tmp_path)
    assert tools.ffmpeg == ff and tools.whisper_cli == wc


def test_missing_whisper_cli_is_reported(tmp_path, monkeypatch):
    monkeypatch.delenv("TEXTCAPTION_WHISPER_CLI", raising=False)
    _touch(tmp_path, "ffmpeg")
    with pytest.raises(ToolMissing) as e:
        find_tools(tmp_path)
    assert e.value.name == "whisper-cli"


def test_whisper_cli_env_override(tmp_path, monkeypatch):
    _touch(tmp_path, "ffmpeg")
    fake = tmp_path / "fake_whisper.cmd"
    fake.write_bytes(b"")
    monkeypatch.setenv("TEXTCAPTION_WHISPER_CLI", str(fake))
    assert find_tools(tmp_path).whisper_cli == fake


def test_system_ffmpeg_is_used_when_running_from_source(tmp_path, monkeypatch):
    import shutil
    if not shutil.which("ffmpeg"):
        pytest.skip("no ffmpeg on PATH")
    monkeypatch.delenv("TEXTCAPTION_WHISPER_CLI", raising=False)
    _touch(tmp_path, "whisper-cli")
    assert find_tools(tmp_path).ffmpeg.name.startswith("ffmpeg")
