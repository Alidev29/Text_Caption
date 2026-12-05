from dataclasses import replace
from pathlib import Path

import pytest

from textcaption.whisper import (Settings, Stopped, WhisperFailed, command, default_threads, progress_from_line,
                                 device_from_log, language_from_log, run, segment_from_line, timings)
from textcaption.whisperjson import parse_segments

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


def test_prompt_is_carried_through_the_whole_file():
    cmd = command(Path("w.exe"), replace(S, prompt="x"), Path("a.wav"), Path("o"), 8)
    assert "--carry-initial-prompt" in cmd
    assert "--carry-initial-prompt" not in command(Path("w.exe"), S, Path("a.wav"), Path("o"), 8)


LOG = """whisper_print_timings:     load time =  1500.00 ms
whisper_print_timings:   encode time = 20000.00 ms
whisper_print_timings:    total time = 31500.50 ms
"""


def test_timings_read_load_and_total_seconds():
    assert timings(LOG) == (1.5, 31.5005)
    assert timings("nothing here") == (None, None)


def test_run_reports_whisper_timings(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_TIMINGS", "1")
    r = run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert (r.load_seconds, r.total_seconds) == (1.5, 31.5)


def test_failure_names_the_exit_code_in_hex(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "crash")  # exits with no output, like an access violation
    with pytest.raises(WhisperFailed, match=r"^exit code \d+ \(0x[0-9A-F]{8}\)$"):
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)


def test_exit_text_shows_windows_crash_codes_in_hex():
    from textcaption.whisper import exit_text
    assert exit_text(3221225477) == "exit code 3221225477 (0xC0000005)"   # access violation
    assert exit_text(-1073741819) == "exit code -1073741819 (0xC0000005)"


def test_ticks_while_whisper_runs(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_SLEEP", "0.5")
    ticks = []
    run(fake_whisper, S, tmp_path / "a.wav", tmp_path, on_tick=ticks.append, tick_seconds=0.1)
    assert ticks and ticks == sorted(ticks)


def test_hidden_window_is_optional(fake_whisper, tmp_path):
    import textcaption.whisper as w
    # Compare.cmd shows a console: whisper-cli must share it so closing the window stops it too
    assert w._creationflags(hidden=False) == 0
    assert w._creationflags(hidden=True) == w.NO_WINDOW
    assert run(fake_whisper, S, tmp_path / "a.wav", tmp_path, hidden=False).device == "gpu"


def test_greedy_uses_a_single_beam():
    # whisper-cli uses beam search when the beam size is above 1 (its default is 5)
    assert "-bs" not in command(Path("w.exe"), S, Path("a.wav"), Path("o"), 8)
    cmd = command(Path("w.exe"), replace(S, greedy=True), Path("a.wav"), Path("o"), 8)
    assert cmd[cmd.index("-bs") + 1] == "1"


def test_command_asks_for_progress():
    assert "-pp" in command(Path("w.exe"), S, Path("a.wav"), Path("o"), 8)


def test_progress_from_line():
    assert progress_from_line("whisper_print_progress_callback: progress =  35%") == 35
    assert progress_from_line("whisper_full: progress = 100%") == 100
    assert progress_from_line("whisper_backend_init_gpu: using Vulkan0 backend") is None


def test_run_reports_progress(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_PROGRESS", "1")  # the fake prints 25, 50, 75, 100
    seen = []
    run(fake_whisper, S, tmp_path / "a.wav", tmp_path, on_progress=seen.append)
    assert seen == [25, 50, 75, 100]


def test_run_still_reads_device_and_timings_with_progress(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_PROGRESS", "1")
    monkeypatch.setenv("FAKE_WHISPER_TIMINGS", "1")
    r = run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert r.device == "gpu" and r.load_seconds == 1.5


def test_language_can_be_fixed():
    assert command(Path("w.exe"), S, Path("a.wav"), Path("o"), 8)[5:7] == ["-l", "auto"]
    cmd = command(Path("w.exe"), replace(S, language="ar"), Path("a.wav"), Path("o"), 8)
    assert cmd[cmd.index("-l") + 1] == "ar"



def test_stop_closes_whisper_within_about_a_second(fake_whisper, tmp_path, monkeypatch):
    import time
    monkeypatch.setenv("FAKE_WHISPER_SLEEP", "20")
    t0 = time.perf_counter()
    with pytest.raises(Stopped):
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path, should_stop=lambda: time.perf_counter() - t0 > 0.5)
    assert time.perf_counter() - t0 < 5


def test_stop_also_closes_programs_whisper_started(tmp_path, monkeypatch):
    # like the .cmd wrapper on Windows: the program we start starts another one
    import sys
    import time
    if sys.platform == "win32":
        exe = tmp_path / "wrapper.cmd"
        exe.write_text(f'@"{sys.executable}" -c "import time; time.sleep(20)"\n', encoding="utf-8")
    else:
        exe = tmp_path / "wrapper"
        exe.write_text(f'#!/bin/sh\n"{sys.executable}" -c "import time; time.sleep(20)"\necho done\n')
        exe.chmod(0o755)
    t0 = time.perf_counter()
    with pytest.raises(Stopped):
        run(exe, S, tmp_path / "a.wav", tmp_path, should_stop=lambda: time.perf_counter() - t0 > 0.5)
    assert time.perf_counter() - t0 < 5


def test_segment_from_line_reads_whisper_cli_live_words():
    seg = segment_from_line("[01:02:03.450 --> 01:02:04.000]   meeting\r\n")
    assert seg == {"text": " meeting", "offsets": {"from": 3723450, "to": 3724000}}
    assert segment_from_line("[00:00:00.000 --> 00:00:00.320]  مرحبا\n")["text"] == "مرحبا"
    assert segment_from_line("whisper_print_progress_callback: progress =  35%\n") is None
    assert segment_from_line("\n") is None


def test_live_words_match_the_json(fake_whisper, tmp_path):
    r = run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert parse_segments(r.heard).words == r.transcript.words


def test_failed_run_keeps_the_words_heard_before_it_failed(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(Path(__file__).parent / "data" / "whisper_gpu_part.json"))
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu-mid")
    monkeypatch.setenv("FAKE_WHISPER_HEARD", "2")
    with pytest.raises(WhisperFailed) as err:
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert [w.text for w in parse_segments(err.value.heard).words] == ["واحد", "اثنين"]


def test_failure_with_nothing_heard_keeps_nothing(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")
    with pytest.raises(WhisperFailed) as err:
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert err.value.heard == []


def test_failure_message_leaves_out_the_words(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(Path(__file__).parent / "data" / "whisper_gpu_part.json"))
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu-mid")
    monkeypatch.setenv("FAKE_WHISPER_HEARD", "2")
    with pytest.raises(WhisperFailed) as err:
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert "device lost" in str(err.value) and "-->" not in str(err.value)


def test_language_from_log():
    assert language_from_log("whisper_full_with_state: auto-detected language: ar (p = 0.97)\n") == "ar"
    assert language_from_log("nothing here") is None


def test_failed_run_keeps_the_language_and_the_last_percent(fake_whisper, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(Path(__file__).parent / "data" / "whisper_gpu_part.json"))
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu-mid")
    monkeypatch.setenv("FAKE_WHISPER_HEARD", "2")
    monkeypatch.setenv("FAKE_WHISPER_GPU_PERCENT", "30")
    with pytest.raises(WhisperFailed) as err:
        run(fake_whisper, S, tmp_path / "a.wav", tmp_path)
    assert err.value.language == "ar" and err.value.percent == 30
