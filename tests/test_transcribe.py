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
from textcaption.whisper import WhisperFailed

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
