from dataclasses import replace
from pathlib import Path

import pytest

from textcaption.whisper import (Settings, WhisperFailed, command, default_threads,
                                 device_from_log, run)

S = Settings(Path("m.bin"), gpu=True, vad_model=Path("v.bin"))


def test_command_gpu_and_cpu_and_prompt():
    cmd = command(Path("w.exe"), S, Path("a.wav"), Path("o"), 8)
    assert "-ng" not in cmd and "-oj" in cmd and cmd[cmd.index("-ml") + 1] == "1"
    assert cmd[cmd.index("-l") + 1] == "auto" and "--vad" in cmd and "-sow" in cmd
    assert cmd[cmd.index("-vm") + 1] == "v.bin" and cmd[cmd.index("-t") + 1] == "8"
    assert "--prompt" not in cmd
    cpu = command(Path("w.exe"), replace(S, gpu=False, prompt="مرحبا meeting"), Path("a.wav"), Path("o"), 8)
    assert "-ng" in cpu and cpu[cpu.index("--prompt") + 1] == "مرحبا meeting"


def test_command_keeps_the_log_that_names_the_device():
    # -np ("no prints") would also hide the backend lines device_from_log reads
    assert "-np" not in command(Path("w.exe"), S, Path("a.wav"), Path("o"), 8)


def test_default_threads_is_at_least_one():
    assert default_threads() >= 1


def test_device_from_log():
    assert device_from_log("whisper_backend_init_gpu: using Vulkan0 backend\n") == "gpu"
    assert device_from_log("whisper_backend_init: no GPU found") == "cpu"


def test_run_parses_output_and_reports_device(fake_whisper, tmp_path):
    r = run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert r.device == "gpu" and r.transcript.language == "ar"
    assert r.transcript.words[0].text == "مرحبا" and r.seconds >= 0
    assert run(fake_whisper, replace(S, gpu=False), tmp_path / "a.wav", tmp_path).device == "cpu"


def test_run_does_not_reuse_an_old_output(fake_whisper, tmp_path, monkeypatch):
    run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")
    with pytest.raises(WhisperFailed):
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert not (tmp_path / "out.json").exists()


def test_run_failure_raises_with_stderr_tail(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")
    with pytest.raises(WhisperFailed, match="failed to encode"):
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
