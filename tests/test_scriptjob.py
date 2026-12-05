from pathlib import Path

import pytest

from conftest import make_media
from textcaption.align import ScriptMismatch
from textcaption.scriptjob import SCRIPT_MODELS, caption_from_script
from textcaption.tools import ToolMissing, Tools
from textcaption.transcribe import VAD, arabic_reason

SCRIPT = "مرحبا يا جماعة، today we talk [لقطة شاشة] about the project؟ end"


@pytest.fixture
def models(tmp_path):
    folder = tmp_path / "models"
    folder.mkdir()
    for name in (SCRIPT_MODELS["base"], VAD):
        (folder / name).write_bytes(b"model")
    return folder


@pytest.fixture
def tools(ffmpeg, fake_whisper):
    return Tools(Path(ffmpeg), fake_whisper)


@pytest.fixture
def clip(tmp_path, ffmpeg):
    folder = tmp_path / "فيديوهات"
    folder.mkdir()
    return make_media(ffmpeg, folder / "درس 1.mp3", "-f", "lavfi", "-i", "sine=duration=5")


@pytest.fixture
def script(tmp_path):
    path = tmp_path / "سكربت الدرس.txt"
    path.write_bytes(SCRIPT.encode("utf-16"))
    return path


def _run(clip, script, tools, models, tmp_path, **kw):
    return caption_from_script(clip, script, tools, models, tmp_path / "home", tmp_path / "work", **kw)


@pytest.mark.ffmpeg
def test_one_model_writes_plain_srt_with_script_text(clip, script, tools, models, tmp_path):
    out = _run(clip, script, tools, models, tmp_path)
    assert [p.name for p in out] == ["درس 1.srt"]
    text = out[0].read_text("utf-8")
    assert "-->" in text and "the project؟" in text and "لقطة" not in text
    assert not (tmp_path / "work").exists()


@pytest.mark.ffmpeg
def test_two_models_write_one_srt_each_and_a_timing_file(clip, script, tools, models, tmp_path):
    (models / SCRIPT_MODELS["small"]).write_bytes(b"model")
    out = _run(clip, script, tools, models, tmp_path)
    assert sorted(p.name for p in out) == ["درس 1 (base).srt", "درس 1 (script timing).txt", "درس 1 (small).srt"]
    lines = (clip.parent / "درس 1 (script timing).txt").read_text("utf-8").splitlines()
    assert [l.split()[0] for l in lines] == ["base", "small"] and "min/hour" in lines[0]


@pytest.mark.ffmpeg
def test_wrong_script_writes_nothing(clip, script, tools, models, tmp_path):
    script.write_text("نص مختلف تماما عن هذا المقطع وما فيه شي مشترك ابدا", encoding="utf-8")
    with pytest.raises(ScriptMismatch) as e:
        _run(clip, script, tools, models, tmp_path)
    assert arabic_reason(e.value) == "السكربت ما يطابق الكلام في المقطع"
    assert sorted(p.name for p in clip.parent.iterdir()) == [clip.name]


def test_unreadable_script_reason(clip, tools, models, tmp_path):
    with pytest.raises(OSError) as e:
        _run(clip, tmp_path, tools, models, tmp_path)  # a folder, not a file
    assert arabic_reason(e.value) == "تعذّر قراءة ملف السكربت"


@pytest.mark.ffmpeg
def test_gpu_failure_falls_back_for_the_script_job_too(clip, script, tools, models, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "gpu")
    fell_back = []
    out = _run(clip, script, tools, models, tmp_path, on_cpu_fallback=lambda: fell_back.append(1))
    assert out[0].exists() and fell_back == [1]


def test_no_script_model_is_an_incomplete_install(clip, script, tools, models, tmp_path):
    (models / SCRIPT_MODELS["base"]).unlink()
    with pytest.raises(ToolMissing):
        _run(clip, script, tools, models, tmp_path)


@pytest.mark.ffmpeg
def test_with_two_models_a_mismatch_on_one_keeps_the_other(clip, script, tools, models, tmp_path, monkeypatch):
    from textcaption import scriptjob
    from textcaption.align import ScriptMismatch as SM
    (models / SCRIPT_MODELS["small"]).write_bytes(b"model")
    real = scriptjob.align_report
    calls = []

    def first_fails(words, heard):
        calls.append(1)
        if len(calls) == 1:
            raise SM("2 of 10 script words matched", 0.1)
        return real(words, heard)
    monkeypatch.setattr(scriptjob, "align_report", first_fails)
    out = _run(clip, script, tools, models, tmp_path)
    assert sorted(p.name for p in out) == ["درس 1 (script timing).txt", "درس 1 (small).srt"]
    timing = (clip.parent / "درس 1 (script timing).txt").read_text("utf-8")
    assert "base  no match (10%)" in timing and "matched" in timing.splitlines()[1]


@pytest.mark.ffmpeg
def test_arabic_script_asks_whisper_for_arabic(clip, script, tools, models, tmp_path, monkeypatch):
    import json
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_WHISPER_LOG", str(log))
    script.write_text("مرحبا يا جماعة، اليوم نتكلم today عن المشروع project؟ [ملاحظة طويلة جدا بالانجليزي english note here]",
                      encoding="utf-8")
    _run(clip, script, tools, models, tmp_path)
    call = json.loads(log.read_text("utf-8").splitlines()[0])
    assert call[call.index("-l") + 1] == "ar"


@pytest.mark.ffmpeg
def test_no_speech_with_a_script_says_no_speech(clip, script, tools, models, tmp_path, monkeypatch):
    from textcaption.transcribe import NoSpeech
    monkeypatch.setenv("FAKE_WHISPER_JSON", str(Path(__file__).parent / "data" / "whisper_empty.json"))
    with pytest.raises(NoSpeech) as e:
        _run(clip, script, tools, models, tmp_path)
    assert arabic_reason(e.value) == "لا يوجد كلام في الملف"


@pytest.mark.ffmpeg
def test_with_two_models_one_hearing_nothing_keeps_the_other(clip, script, tools, models, tmp_path, monkeypatch):
    from textcaption import scriptjob
    (models / SCRIPT_MODELS["small"]).write_bytes(b"model")
    real = scriptjob.heard_words
    calls = []

    def base_hears_nothing(*a, **kw):
        result = real(*a, **kw)
        calls.append(1)
        if len(calls) == 1:
            result.transcript.words = []
        return result
    monkeypatch.setattr(scriptjob, "heard_words", base_hears_nothing)
    out = _run(clip, script, tools, models, tmp_path)
    assert sorted(p.name for p in out) == ["درس 1 (script timing).txt", "درس 1 (small).srt"]
    assert "base  no speech" in (clip.parent / "درس 1 (script timing).txt").read_text("utf-8")
