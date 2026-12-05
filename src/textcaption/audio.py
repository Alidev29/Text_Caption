"""Get the speech audio out of any audio/video file, in the format whisper-cli reads."""

import subprocess
import sys
import wave
from pathlib import Path

# No console window flashing up for each tool run on Windows.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


class NoAudio(Exception):
    """The file has no audio track."""


def wav_command(ffmpeg: str, src: Path, dst: Path) -> list[str]:
    """First audio track only, as 16 kHz mono 16-bit WAV."""
    return [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(src), "-map", "0:a:0", "-vn",
            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)]


def wav_seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def to_wav(ffmpeg: str, src: Path, dst: Path) -> float:
    """Write dst and return its length in seconds."""
    result = subprocess.run(wav_command(ffmpeg, src, dst), capture_output=True,
                            creationflags=NO_WINDOW)
    if result.returncode != 0:
        err = result.stderr.decode("utf-8", errors="replace")
        if "0:a:0" in err and "matches no streams" in err:
            raise NoAudio(str(src))
        raise RuntimeError(err.strip()[-500:] or f"ffmpeg exit code {result.returncode}")
    return wav_seconds(dst)


CUT_CHUNK_FRAMES = 1 << 20  # about a minute of 16 kHz audio at a time, not hours in memory


def cut_wav(src: Path, dst: Path, start: float) -> Path:
    """dst = src from `start` seconds to the end (empty if start is past the end)."""
    with wave.open(str(src)) as w, wave.open(str(dst), "wb") as out:
        out.setparams(w.getparams())
        w.setpos(min(w.getnframes(), int(start * w.getframerate())))
        while chunk := w.readframes(CUT_CHUNK_FRAMES):
            out.writeframes(chunk)
    return dst
