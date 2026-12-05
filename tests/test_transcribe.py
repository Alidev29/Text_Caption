import errno
import json
from pathlib import Path

import pytest

from conftest import make_media
from textcaption import outputs, transcribe
from textcaption.audio import NoAudio
from textcaption.gpustate import gpu_allowed
from textcaption.outputs import CannotWrite
from textcaption.tools import Tools, ToolMissing
from textcaption.transcribe import MODEL, PROMPT, VAD, NoSpeech, arabic_reason, transcribe_file
from textcaption.whisper import Stopped, WhisperFailed

DATA = Path(__file__).parent / "data"


@pytest.fixture
def models(tmp_path):
    folder = tmp_path / "models"
    folder.mkdir()
    for name in (MODEL, VAD):
        (folder / name).write_bytes(b"model")
    return folder


@pytest.fixture
def tools(ffmpeg, fake_whisper):
    return Tools(Path(ffmpeg), fake_whisper)


@pytest.fixture
def clip(tmp_path, ffmpeg):
    folder = tmp_path / "ملفات صوت"
    folder.mkdir()
    return make_media(ffmpeg, folder / "درس 1.mp3", "-f", "lavfi", "-i", "sine=duration=3")


@pytest.fixture
def home(tmp_path):
    return tmp_path / "home"


@pytest.fixture
def work(tmp_path):
    return tmp_path / "home" / "tmp" / "job"


@pytest.fixture
def log(tmp_path, monkeypatch):
    path = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_WHISPER_LOG", str(path))
    return path


def _calls(log):
    return [json.loads(line) for line in log.read_text("utf-8").splitlines()] if log.exists() else []


@pytest.mark.ffmpeg
def test_writes_srt_and_md_with_round_2_settings(clip, tools, models, home, work, log):
    out = transcribe_file(clip, ("srt", "md"), tools, models, home, work)
    srt, md = out["srt"], out["md"]
    assert srt.name == f"{clip.stem}.srt" and not srt.read_bytes().startswith(b"\xef\xbb\xbf")
    assert "-->" in srt.read_text("utf-8")
    assert md.read_text("utf-8").startswith(f"# {clip.stem}\n")
    call = _calls(log)[0]
    assert "-ng" not in call and "-bs" not in call
    assert call[call.index("--prompt") + 1] == PROMPT and Path(call[call.index("-m") + 1]).name == MODEL
    assert not work.exists()


@pytest.mark.ffmpeg
def test_md_only_writes_only_md(clip, tools, models, home, work):
    assert set(transcribe_file(clip, ("md",), tools, models, home, work)) == {"md"}
    assert not list(clip.parent.glob("*.srt"))


@pytest.mark.ffmpeg
def test_progress_is_passed_on(clip, tools, models, home, work, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_PROGRESS", "1")
    seen = []
    transcribe_file(clip, ("srt",), tools, models, home, work, on_progress=seen.append)
    assert seen == [25, 50, 75, 100]


@pytest.mark.ffmpeg
def test_gpu_failure_redoes_the_file_on_cpu_and_is_remembered(clip, tools, models, home, work, log, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    fell_back = []
    out = transcribe_file(clip, ("srt",), tools, models, home, work, on_cpu_fallback=lambda: fell_back.append(1))
    assert out["srt"].exists() and fell_back == [1]
    assert ["-ng" in c for c in _calls(log)] == [False, True]
    assert not gpu_allowed(home)
    transcribe_file(clip, ("srt",), tools, models, home, work)  # next file: straight to the CPU
    assert ["-ng" in c for c in _calls(log)][2:] == [True]


@pytest.fixture
def gpu_fails_midway(monkeypatch, tmp_path):
    """The graphics chip hears 2 of 4 words (to 1.0 s) and fails; the CPU gets the rest from 1.0 s."""
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(DATA / "whisper_gpu_part.json"))
    monkeypatch.setenv("FAKE_WHISPER_CPU_JSON", str(DATA / "whisper_cpu_rest.json"))
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu-mid")
    monkeypatch.setenv("FAKE_WHISPER_HEARD", "2")
    wav_log = tmp_path / "wav_seconds.txt"
    monkeypatch.setenv("FAKE_WHISPER_WAV_LOG", str(wav_log))
    return wav_log


@pytest.mark.ffmpeg
def test_gpu_failure_midway_keeps_what_was_heard_and_does_only_the_rest_on_cpu(
        clip, tools, models, home, work, log, gpu_fails_midway):
    fell_back = []
    out = transcribe_file(clip, ("srt",), tools, models, home, work, on_cpu_fallback=lambda: fell_back.append(1))
    assert fell_back == [1] and ["-ng" in c for c in _calls(log)] == [False, True]
    seconds = [float(x) for x in gpu_fails_midway.read_text().split()]
    assert abs(seconds[0] - 3.0) < 0.05 and abs(seconds[1] - 2.0) < 0.05  # the CPU only gets 1.0 s onwards
    text = out["srt"].read_text("utf-8")
    assert "واحد اثنين ثلاثة أربعة" in text  # heard on the graphics chip + the CPU's rest, in order
    assert "00:00:00,000 --> 00:00:02,400" in text  # the rest's times moved back to where it was cut
    assert not gpu_allowed(home)


@pytest.mark.ffmpeg
def test_progress_after_a_midway_failure_goes_on_from_the_graphics_chips_percent(
        clip, tools, models, home, work, gpu_fails_midway, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_PROGRESS", "1")
    monkeypatch.setenv("FAKE_WHISPER_GPU_PERCENT", "30")  # whisper's own percent, not the cut's share
    seen = []
    transcribe_file(clip, ("srt",), tools, models, home, work, on_progress=seen.append)
    assert seen == [30, 47, 65, 82, 100]


@pytest.mark.ffmpeg
def test_the_rest_keeps_the_language_heard_at_the_start(clip, tools, models, home, work, log, gpu_fails_midway):
    transcribe_file(clip, ("srt",), tools, models, home, work)
    gpu_call, cpu_call = _calls(log)
    assert gpu_call[gpu_call.index("-l") + 1] == "auto"
    assert cpu_call[cpu_call.index("-l") + 1] == "ar"  # not guessed again from the middle of the file


@pytest.mark.ffmpeg
def test_punctuation_at_the_cut_joins_the_word_before_it(clip, tools, models, home, work, gpu_fails_midway,
                                                         monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_CPU_JSON", str(DATA / "whisper_cpu_rest_punct.json"))
    out = transcribe_file(clip, ("srt",), tools, models, home, work)
    assert "واحد اثنين، ثلاثة" in out["srt"].read_text("utf-8")


@pytest.mark.ffmpeg
def test_stop_during_the_rest_stops_and_does_not_blame_the_graphics_chip(
        clip, tools, models, home, work, gpu_fails_midway, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_SLEEP", "20")
    fell_back = []
    with pytest.raises(Stopped):
        transcribe_file(clip, ("srt",), tools, models, home, work, on_cpu_fallback=lambda: fell_back.append(1),
                        should_stop=lambda: bool(fell_back))  # the owner presses إيقاف during the CPU part
    assert gpu_allowed(home)


@pytest.mark.ffmpeg
def test_failure_near_the_end_needs_no_cpu_run(clip, tools, models, home, work, log, gpu_fails_midway, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_HEARD", "4")  # all words heard, to 2.4 s of 3 s: too little left
    fell_back = []
    out = transcribe_file(clip, ("srt",), tools, models, home, work, on_cpu_fallback=lambda: fell_back.append(1))
    assert ["-ng" in c for c in _calls(log)] == [False]
    assert "واحد اثنين ثلاثة أربعة" in out["srt"].read_text("utf-8")
    assert not fell_back  # no "going on with the CPU" toast when the CPU is not used
    assert gpu_allowed(home)  # nothing proves it was the graphics chip


@pytest.mark.ffmpeg
def test_gpu_failure_before_any_word_redoes_the_whole_file(clip, tools, models, home, work, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    wav_log = tmp_path / "wav_seconds.txt"
    monkeypatch.setenv("FAKE_WHISPER_WAV_LOG", str(wav_log))
    transcribe_file(clip, ("srt",), tools, models, home, work)
    assert abs(float(wav_log.read_text().split()[-1]) - 3.0) < 0.05


@pytest.mark.ffmpeg
def test_cpu_failure_too_is_reported(clip, tools, models, home, work, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")
    with pytest.raises(WhisperFailed):
        transcribe_file(clip, ("srt",), tools, models, home, work)
    assert sorted(p.name for p in clip.parent.iterdir()) == [clip.name]


@pytest.mark.ffmpeg
def test_no_speech_writes_nothing(clip, tools, models, home, work, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(DATA / "whisper_empty.json"))
    with pytest.raises(NoSpeech):
        transcribe_file(clip, ("srt", "md"), tools, models, home, work)
    assert sorted(p.name for p in clip.parent.iterdir()) == [clip.name]


@pytest.mark.ffmpeg
def test_unwritable_folder_fails_before_whisper_runs(clip, tools, models, home, work, log, monkeypatch):
    def refuse(folder):
        raise CannotWrite(str(folder))
    monkeypatch.setattr(outputs, "check_writable", refuse)
    with pytest.raises(CannotWrite):
        transcribe_file(clip, ("srt",), tools, models, home, work)
    assert _calls(log) == []


def test_missing_model_is_reported_as_incomplete_install(clip, tools, models, home, work):
    (models / MODEL).unlink()
    with pytest.raises(ToolMissing) as e:
        transcribe_file(clip, ("srt",), tools, models, home, work)
    assert arabic_reason(e.value) == "البرنامج غير مكتمل، أعد التثبيت"


def test_arabic_reasons():
    assert arabic_reason(NoAudio("x")) == "لا يوجد صوت في الملف"
    assert arabic_reason(NoSpeech()) == "لا يوجد كلام في الملف"
    assert arabic_reason(CannotWrite("x")) == "لا يمكن الحفظ في هذا المجلد"
    assert arabic_reason(ToolMissing("whisper-cli")) == "البرنامج غير مكتمل، أعد التثبيت"
    assert arabic_reason(OSError(errno.ENOSPC, "full")) == "المساحة على القرص لا تكفي"
    assert arabic_reason(WhisperFailed("exit code 1")) == "تعذّر استخراج النص"
    assert arabic_reason(ValueError("?")) == "خطأ غير متوقع"


def test_ffmpeg_disk_full_message_is_recognised():
    # ffmpeg reports a full disk in its error text, not as an OSError
    err = RuntimeError("audio.wav: No space left on device")
    assert arabic_reason(err) == "المساحة على القرص لا تكفي"
    assert arabic_reason(RuntimeError("There is not enough space on the disk.")) == "المساحة على القرص لا تكفي"


@pytest.mark.ffmpeg
def test_gpu_is_not_blamed_when_the_cpu_fails_too(clip, tools, models, home, work, monkeypatch):
    # then the cause was not the graphics chip (memory, a broken model...): keep trying it
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")
    with pytest.raises(WhisperFailed):
        transcribe_file(clip, ("srt",), tools, models, home, work)
    assert gpu_allowed(home)


@pytest.mark.ffmpeg
def test_fast_setting_uses_greedy_decoding(clip, tools, models, home, work, log):
    from textcaption.prefs import Prefs
    transcribe_file(clip, ("srt",), tools, models, home, work, prefs=Prefs(fast=True))
    call = _calls(log)[0]
    assert call[call.index("-bs") + 1] == "1"


@pytest.mark.ffmpeg
def test_two_main_models_write_one_set_each_and_a_timing_file(clip, tools, models, home, work, log):
    from textcaption.transcribe import MAIN_MODELS
    (models / MAIN_MODELS["q5"]).write_bytes(b"model")
    out = transcribe_file(clip, ("srt", "md"), tools, models, home, work)
    names = sorted(p.name for p in clip.parent.iterdir() if p != clip)
    stem = clip.stem
    assert names == sorted([f"{stem} (q8).srt", f"{stem} (q8).md", f"{stem} (q5).srt", f"{stem} (q5).md",
                            f"{stem} (model timing).txt"])
    assert out["srt"].name == f"{stem} (q8).srt"
    lines = (clip.parent / f"{stem} (model timing).txt").read_text("utf-8").splitlines()
    assert [l.split()[0] for l in lines] == ["q8", "q5"] and all("min/hour" in l for l in lines)
    assert [Path(c[c.index("-m") + 1]).name for c in _calls(log)] == [MAIN_MODELS["q8"], MAIN_MODELS["q5"]]


@pytest.mark.ffmpeg
def test_one_main_model_writes_plain_names(clip, tools, models, home, work):
    out = transcribe_file(clip, ("srt",), tools, models, home, work)
    assert out["srt"].name == f"{clip.stem}.srt"


@pytest.mark.ffmpeg
def test_only_the_lighter_model_works_alone(clip, tools, models, home, work, log):
    from textcaption.transcribe import MAIN_MODELS
    (models / MAIN_MODELS["q5"]).write_bytes(b"model")
    (models / MODEL).unlink()  # a release that keeps q5 only
    out = transcribe_file(clip, ("srt",), tools, models, home, work)
    assert out["srt"].name == f"{clip.stem}.srt"
    assert [Path(c[c.index("-m") + 1]).name for c in _calls(log)] == [MAIN_MODELS["q5"]]


@pytest.mark.ffmpeg
def test_in_the_comparison_each_model_tries_the_graphics_chip(clip, tools, models, home, work, log, monkeypatch):
    from textcaption.transcribe import MAIN_MODELS
    (models / MAIN_MODELS["q5"]).write_bytes(b"model")
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    transcribe_file(clip, ("srt",), tools, models, home, work)
    assert ["-ng" in c for c in _calls(log)] == [False, True, False, True]  # q8 gpu, cpu; q5 gpu, cpu
    timing = (clip.parent / f"{clip.stem} (model timing).txt").read_text("utf-8")
    assert timing.count("device=cpu (graphics failed)") == 2


@pytest.mark.ffmpeg
def test_each_model_is_named_before_its_progress(clip, tools, models, home, work):
    from textcaption.transcribe import MAIN_MODELS
    (models / MAIN_MODELS["q5"]).write_bytes(b"model")
    named = []
    transcribe_file(clip, ("srt",), tools, models, home, work, on_model=named.append)
    assert named == ["q8", "q5"]
