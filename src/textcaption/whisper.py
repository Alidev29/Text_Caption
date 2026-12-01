"""Run whisper-cli (whisper.cpp) on a WAV file and read back its words."""

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from textcaption.audio import NO_WINDOW
from textcaption.whisperjson import Transcript, parse


@dataclass(frozen=True)
class Settings:
    model: Path
    gpu: bool
    vad_model: Path
    prompt: str | None = None


@dataclass
class RunResult:
    transcript: Transcript
    seconds: float   # wall-clock time of the whisper-cli run
    device: str      # "gpu" or "cpu": what whisper-cli really used


class WhisperFailed(Exception):
    """whisper-cli failed; the message is the end of its error output."""


def command(exe: Path, s: Settings, wav: Path, out_prefix: Path, threads: int) -> list[str]:
    cmd = [str(exe), "-m", str(s.model), "-f", str(wav), "-l", "auto", "-t", str(threads),
           "-oj", "-of", str(out_prefix),
           "-ml", "1", "-sow",  # one segment per whole word, with its own start and end
           "-np",               # no live text on stdout (we read the JSON file)
           "--vad", "-vm", str(s.vad_model)]  # skip silence and music: no invented text
    if not s.gpu:
        cmd.append("-ng")
    if s.prompt:
        cmd += ["--prompt", s.prompt]
    return cmd


def default_threads() -> int:
    # cpu_count counts both threads of each core; whisper runs best on one per real core.
    return max(1, (os.cpu_count() or 2) // 2)


def device_from_log(log: str) -> str:
    return "gpu" if re.search(r"using Vulkan\d* backend", log) else "cpu"


def run(exe: Path, s: Settings, wav: Path, work: Path) -> RunResult:
    out_prefix = work / "out"
    out_json = out_prefix.with_suffix(".json")
    out_json.unlink(missing_ok=True)  # never read an earlier run's result
    t0 = time.perf_counter()
    result = subprocess.run(command(exe, s, wav, out_prefix, default_threads()),
                            capture_output=True, creationflags=NO_WINDOW)
    seconds = time.perf_counter() - t0
    log = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    if result.returncode != 0 or not out_json.exists():
        tail = "\n".join(log.strip().splitlines()[-5:])
        raise WhisperFailed(tail or f"whisper-cli exit code {result.returncode}")
    return RunResult(parse(out_json.read_bytes()), seconds, device_from_log(log))
