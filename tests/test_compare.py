import os
import shutil
from pathlib import Path

import pytest

from conftest import make_media
from textcaption import compare
from textcaption.compare import RUNS, RunReport, result_dir, results_text

DATA = Path(__file__).parent / "data"


@pytest.fixture
def root(tmp_path, ffmpeg, fake_whisper):
    """An unzipped comparison folder with a fake whisper-cli and the real ffmpeg."""
    r = tmp_path / "TextCaption-compare"
    (r / "bin").mkdir(parents=True)
    (r / "models").mkdir()
    shutil.copy(fake_whisper, r / "bin" / fake_whisper.name)
    os.symlink(ffmpeg, r / "bin" / "ffmpeg")
    for name in ("ggml-large-v3-turbo-q8_0.bin", "ggml-silero-v5.1.2.bin"):
        (r / "models" / name).write_bytes(b"model")
    return r


@pytest.fixture
def clip(tmp_path, ffmpeg):
    folder = tmp_path / "مجلد تجربة"
    folder.mkdir()
    return make_media(ffmpeg, folder / "مقطع.mp3", "-f", "lavfi", "-i", "sine=duration=3")


def _out(clip):
    return clip.parent / f"{clip.stem}_compare"


@pytest.mark.ffmpeg
def test_all_runs_write_files_and_results(root, clip):
    reports = compare.compare(clip, root, say=lambda *a: None)
    assert [r.status for r in reports] == ["ok"] * 5
    out = _out(clip)
    assert (out / "A_graphics_prompt_1_beam_search_BOM.srt").read_bytes().startswith(b"\xef\xbb\xbf")
    assert not (out / "A_graphics_prompt_1_beam_search.srt").read_bytes().startswith(b"\xef\xbb\xbf")
    assert "مرحبا" in (out / "E_cpu_only_prompt_2_greedy.srt").read_text("utf-8")
    assert (out / "D_graphics_prompt_2_greedy.md").read_text("utf-8").startswith("# مقطع\n")
    assert "Limit: 40 minutes per hour of audio." in (out / "results.txt").read_text("utf-8")
    assert not list(root.glob("work*"))


@pytest.mark.ffmpeg
def test_runs_use_their_model_device_and_prompt(root, clip, tmp_path, monkeypatch):
    import json
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_WHISPER_LOG", str(log))
    compare.compare(clip, root, say=lambda *a: None)
    calls = [json.loads(line) for line in log.read_text("utf-8").splitlines()][1:]  # after the warm-up
    models = [Path(c[c.index("-m") + 1]).name for c in calls]
    assert models == ["ggml-large-v3-turbo-q8_0.bin"] * 5
    assert ["-ng" in c for c in calls] == [False, False, False, False, True]
    assert ["-bs" in c for c in calls] == [False, True, False, True, True]
    prompts = [c[c.index("--prompt") + 1] for c in calls]
    assert prompts == [compare.PROMPT_1] * 2 + [compare.PROMPT_2] * 3


def test_prompt_2_is_prompt_1_with_hamza_and_punctuation():
    # Whisper copies its prompt's style. Only the style may change, or C/D cannot be
    # compared with A/B: no new sentence (and no stock phrase Whisper might repeat).
    assert all(ch in compare.PROMPT_2 for ch in "أ،:") and "،" not in compare.PROMPT_1
    assert "إن شاء الله" not in compare.PROMPT_2
    assert len(compare.PROMPT_2.split()) <= len(compare.PROMPT_1.split()) + 1


def test_prompts_do_not_give_away_the_test_clip():
    # Words from the owner's test script (a talk about robots): a prompt holding them
    # would make the runs that use it look better than they are.
    for prompt in (compare.PROMPT_1, compare.PROMPT_2):
        for word in ("روبوت", "آلي", "آلة", "sensor", "motor", "controller", "engineering"):
            assert word not in prompt.lower()


@pytest.mark.ffmpeg
def test_gpu_failure_does_not_stop_other_runs(root, clip, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    statuses = [r.status for r in compare.compare(clip, root, say=lambda *a: None)]
    assert all(s.startswith("failed:") and "device lost" in s for s in statuses[:4])
    assert statuses[4] == "ok"  # E runs on the CPU
    assert not (_out(clip) / "A_graphics_prompt_1_beam_search.srt").exists()


@pytest.mark.ffmpeg
def test_missing_model_is_skipped(root, clip):
    (root / "models" / "ggml-large-v3-turbo-q8_0.bin").unlink()
    reports = compare.compare(clip, root, say=lambda *a: None)
    assert {r.status for r in reports} == {"skipped: model not available"}


@pytest.mark.ffmpeg
def test_silent_clip_gives_empty_srt_and_no_speech_md(root, clip, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(DATA / "whisper_empty.json"))
    compare.compare(clip, root, say=lambda *a: None)
    assert (_out(clip) / "E_cpu_only_prompt_2_greedy.srt").read_text("utf-8") == ""
    assert "(no speech found)" in (_out(clip) / "E_cpu_only_prompt_2_greedy.md").read_text("utf-8")


@pytest.mark.ffmpeg
def test_no_audio_exits_2(root, tmp_path, ffmpeg, capsys):
    video = make_media(ffmpeg, tmp_path / "v.mp4", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1")
    assert compare.main([str(video)], root) == 2
    assert "This file has no audio track." in capsys.readouterr().out


def test_no_file_given_explains_what_to_do(tmp_path, capsys):
    assert compare.main([], tmp_path) == 2
    assert "Drag a clip (5-10 minutes) onto Compare.cmd." in capsys.readouterr().out


def test_result_dir_never_overwrites(tmp_path):
    clip = tmp_path / "x.mp3"
    clip.touch()
    assert result_dir(clip).name == "x_compare"
    assert result_dir(clip).name == "x_compare (2)"


def test_slug():
    assert RUNS[0].slug == "graphics_prompt_1_beam_search"
    assert RUNS[4].slug == "cpu_only_prompt_2_greedy"


def test_gpu_run_that_used_cpu_is_flagged():
    text = results_text("x.mp3", 120.0, [RunReport(RUNS[0], "ok", 60.0, "cpu", 30.0, "ar")])
    assert "graphics not used (fell back to CPU)" in text and "30.0" in text
    assert "Limit: 40 minutes per hour of audio." in text


@pytest.mark.ffmpeg
def test_invalid_output_fails_that_run_only(root, clip, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_BAD_JSON", "1")
    reports = compare.compare(clip, root, say=lambda *a: None)
    assert all(r.status.startswith("failed: JSONDecodeError") for r in reports)
    assert (_out(clip) / "results.txt").exists()


@pytest.mark.ffmpeg
def test_another_runs_work_folder_is_left_alone(root, clip):
    other = root / "work"  # what the previous version used for every clip
    other.mkdir()
    (other / "audio.wav").write_bytes(b"busy")
    compare.compare(clip, root, say=lambda *a: None)
    assert (other / "audio.wav").read_bytes() == b"busy"


@pytest.mark.ffmpeg
def test_minutes_per_hour_leave_out_model_loading(root, clip, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_TIMINGS", "1")  # load 1.5 s, total 31.5 s
    r = compare.compare(clip, root, say=lambda *a: None)[1]
    assert r.load_seconds == 1.5
    assert r.minutes_per_hour == pytest.approx(30.0 / 3.0 * 60, rel=0.02)  # 3 s clip


@pytest.mark.ffmpeg
def test_several_dropped_clips_are_each_compared(root, clip, ffmpeg, capsys):
    second = make_media(ffmpeg, clip.parent / "ثاني.mp3", "-f", "lavfi", "-i", "sine=duration=2")
    assert compare.main([str(clip), str(second)], root) == 0
    assert _out(clip).exists() and (clip.parent / "ثاني_compare").exists()


@pytest.mark.ffmpeg
def test_broken_file_gives_a_short_message(root, tmp_path, capsys):
    bad = tmp_path / "bad.mp3"
    bad.write_bytes(b"not audio")
    assert compare.main([str(bad)], root) == 1
    assert "Could not read this file" in capsys.readouterr().out


@pytest.mark.ffmpeg
def test_graphics_warm_up_runs_first_and_is_not_reported(root, clip, tmp_path, monkeypatch):
    # One-time costs (driver shader cache, cold memory) must not land in run A's time.
    import json
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_WHISPER_LOG", str(log))
    reports = compare.compare(clip, root, say=lambda *a: None)
    calls = [json.loads(line) for line in log.read_text("utf-8").splitlines()]
    assert len(calls) == 6 and len(reports) == 5
    assert "-ng" not in calls[0] and Path(calls[0][calls[0].index("-f") + 1]).name == "warmup.wav"
    rows = [l for l in (_out(clip) / "results.txt").read_text("utf-8").splitlines() if l[1:2] == " "]
    assert [r[0] for r in rows] == list("ABCDE")  # no row for the warm-up


@pytest.mark.ffmpeg
def test_failed_warm_up_does_not_stop_the_runs(root, clip, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    assert compare.compare(clip, root, say=lambda *a: None)[4].status == "ok"


def test_warm_up_clip_is_the_first_seconds(tmp_path):
    import wave
    src = tmp_path / "audio.wav"
    with wave.open(str(src), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000 * 5)  # 5 s
    dst = compare.warm_up_clip(src, tmp_path / "warmup.wav", seconds=2)
    with wave.open(str(dst)) as w:
        assert w.getnframes() == 32000 and w.getframerate() == 16000


def test_results_say_small_speed_differences_are_noise():
    text = results_text("x.mp3", 120.0, [RunReport(RUNS[0], "ok", 60.0, "gpu", 30.0, "ar")])
    assert "less than 15%" in text
