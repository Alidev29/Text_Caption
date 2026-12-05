from pathlib import Path

import pytest

from conftest import make_media
from textcaption.audio import NoAudio, cut_wav, to_wav, wav_command, wav_seconds

SINE = ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]
SINE_HIGH = ["-f", "lavfi", "-i", "sine=frequency=880:duration=2"]
BLACK = ["-f", "lavfi", "-i", "color=c=black:s=64x64:d=2"]


def test_wav_command_first_audio_stream_16k_mono():
    cmd = wav_command("ffmpeg", Path("in.mp4"), Path("out.wav"))
    assert cmd[cmd.index("-map") + 1] == "0:a:0"
    assert cmd[cmd.index("-ar") + 1] == "16000" and cmd[cmd.index("-ac") + 1] == "1"
    assert cmd[cmd.index("-c:a") + 1] == "pcm_s16le" and cmd[-1] == "out.wav"


@pytest.mark.ffmpeg
def test_to_wav_from_video_with_two_audio_tracks(ffmpeg, tmp_path):
    clip = make_media(ffmpeg, tmp_path / "two.mkv", *BLACK, *SINE, *SINE_HIGH,
                      "-map", "0:v", "-map", "1:a", "-map", "2:a", "-shortest")
    out = tmp_path / "a.wav"
    assert abs(to_wav(ffmpeg, clip, out) - 2.0) < 0.05
    import wave
    with wave.open(str(out)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)


@pytest.mark.ffmpeg
def test_video_without_audio_raises_no_audio(ffmpeg, tmp_path):
    silent_video = make_media(ffmpeg, tmp_path / "v.mp4", *BLACK)
    with pytest.raises(NoAudio):
        to_wav(ffmpeg, silent_video, tmp_path / "a.wav")


@pytest.mark.ffmpeg
def test_broken_file_raises_runtime_error(ffmpeg, tmp_path):
    bad = tmp_path / "bad.mp3"
    bad.write_bytes(b"not audio at all")
    with pytest.raises(RuntimeError):
        to_wav(ffmpeg, bad, tmp_path / "a.wav")


@pytest.mark.ffmpeg
def test_arabic_file_name(ffmpeg, tmp_path):
    src = make_media(ffmpeg, tmp_path / "مقطع تجربة.mp3", "-f", "lavfi", "-i", "sine=duration=1")
    assert to_wav(ffmpeg, src, tmp_path / "a.wav") > 0.9


@pytest.mark.ffmpeg
def test_wav_seconds(ffmpeg, tmp_path):
    wav = make_media(ffmpeg, tmp_path / "x.wav", *SINE, "-ar", "16000")
    assert abs(wav_seconds(wav) - 2.0) < 0.01


def test_cut_wav_keeps_the_audio_after_a_point(ffmpeg, tmp_path):
    wav = make_media(ffmpeg, tmp_path / "x.wav", *SINE, "-ar", "16000", "-ac", "1")
    rest = cut_wav(wav, tmp_path / "rest.wav", 1.25)
    assert abs(wav_seconds(rest) - 0.75) < 0.01
    assert wav_seconds(cut_wav(wav, tmp_path / "none.wav", 5.0)) == 0


def test_cut_wav_copies_in_pieces(ffmpeg, tmp_path, monkeypatch):
    from textcaption import audio
    monkeypatch.setattr(audio, "CUT_CHUNK_FRAMES", 1000)  # a few pieces for a short file
    wav = make_media(ffmpeg, tmp_path / "x.wav", *SINE, "-ar", "16000", "-ac", "1")
    rest = cut_wav(wav, tmp_path / "rest.wav", 0.5)
    assert rest.read_bytes()[-32000:] == wav.read_bytes()[-32000:]  # the last second, byte for byte
    assert abs(wav_seconds(rest) - 1.5) < 0.01
