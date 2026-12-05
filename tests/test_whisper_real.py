"""Real whisper-cli runs (CI). Needs TEXTCAPTION_WHISPER_CLI, TEXTCAPTION_MODEL,
TEXTCAPTION_VAD and TEXTCAPTION_SAMPLE (a short public speech WAV, 16 kHz mono)."""
import os
from pathlib import Path

import pytest

from conftest import make_media
from textcaption.audio import wav_seconds
from textcaption.whisper import Settings, run
from textcaption.whisperjson import parse_segments

pytestmark = pytest.mark.whisper


@pytest.fixture
def real():
    names = ["TEXTCAPTION_WHISPER_CLI", "TEXTCAPTION_MODEL", "TEXTCAPTION_VAD", "TEXTCAPTION_SAMPLE"]
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        pytest.fail(f"real whisper tests need {missing}")  # selected on purpose: never skip silently
    return [Path(os.environ[n]) for n in names]


def test_real_whisper_on_speech_sample(real, tmp_path):
    exe, model, vad, sample = real
    progress = []
    r = run(exe, Settings(model, gpu=False, vad_model=vad), sample, tmp_path, on_progress=progress.append)
    words = r.transcript.words
    assert all(0 <= p <= 100 for p in progress) and progress == sorted(progress)
    print(f"{len(words)} words, {r.seconds:.1f}s, language={r.transcript.language}")
    assert len(words) > 5
    starts = [w.start for w in words]
    assert starts == sorted(starts) and words[-1].end <= wav_seconds(sample) + 0.5
    # The words printed while it works are what is kept if the graphics chip fails midway.
    assert parse_segments(r.heard).words == words


def test_real_whisper_silence_gives_no_words(real, ffmpeg, tmp_path):
    exe, model, vad, _ = real
    silence = make_media(ffmpeg, tmp_path / "silence.wav", "-f", "lavfi", "-i",
                         "anullsrc=r=16000:cl=mono", "-t", "10", "-c:a", "pcm_s16le")
    r = run(exe, Settings(model, gpu=False, vad_model=vad), silence, tmp_path)
    assert r.transcript.words == []


def test_real_whisper_greedy_with_prompt(real, tmp_path):
    # Round 2 settings: whisper-cli must accept -bs 1 together with the carried prompt.
    exe, model, vad, sample = real
    s = Settings(model, gpu=False, vad_model=vad, prompt="hello, this is a test.", greedy=True)
    assert len(run(exe, s, sample, tmp_path).transcript.words) > 5


def test_real_script_alignment_on_speech_sample(real, tmp_path):
    # the owner's script mode on a public sample: the known words of the JFK clip as the script
    from textcaption.align import align
    from textcaption.audio import wav_seconds
    from textcaption.script import script_words
    exe, model, vad, sample = real
    script = script_words("And so, my fellow Americans: ask not what your country can do for you, "
                          "ask what you can do for your country.")
    heard = run(exe, Settings(model, gpu=False, vad_model=vad), sample, tmp_path).transcript.words
    timed = align(script, heard)
    starts = [t.start for _, t in timed]
    assert starts == sorted(starts) and timed[-1][1].end <= wav_seconds(sample) + 0.5
    assert len(timed) >= 0.8 * len(script)
