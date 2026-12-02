"""Run whisper-cli (whisper.cpp) on a WAV file and read back its words."""

import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from textcaption.audio import NO_WINDOW
from textcaption.whisperjson import Transcript, parse


@dataclass(frozen=True)
class Settings:
    model: Path
    gpu: bool
    vad_model: Path
    prompt: str | None = None
    greedy: bool = False  # keep 1 candidate per token instead of 5 (beam search): faster, maybe less exact


@dataclass
class RunResult:
    transcript: Transcript
    seconds: float                       # wall-clock time of the whole whisper-cli run
    device: str                          # "gpu" or "cpu": what whisper-cli really used
    load_seconds: float | None = None    # model loading, from whisper-cli's own timings
    total_seconds: float | None = None   # loading + transcription, from the same timings


class WhisperFailed(Exception):
    """whisper-cli failed; the message has its exit code and the end of its error output."""


def command(exe: Path, s: Settings, wav: Path, out_prefix: Path, threads: int) -> list[str]:
    cmd = [str(exe), "-m", str(s.model), "-f", str(wav), "-l", "auto", "-t", str(threads),
           "-oj", "-of", str(out_prefix),
           "-ml", "1", "-sow",  # one segment per whole word, with its own start and end
           "--vad", "-vm", str(s.vad_model)]  # skip silence and music: no invented text
    if not s.gpu:
        cmd.append("-ng")
    if s.greedy:
        cmd += ["-bs", "1"]  # beam size 1 = greedy decoding
    if s.prompt:
        # Without --carry-initial-prompt the prompt only helps the first minute or so.
        cmd += ["--prompt", s.prompt, "--carry-initial-prompt"]
    return cmd


def default_threads() -> int:
    # cpu_count counts both threads of each core; whisper runs best on one per real core.
    return max(1, (os.cpu_count() or 2) // 2)


def device_from_log(log: str) -> str:
    return "gpu" if re.search(r"using Vulkan\d* backend", log) else "cpu"


def timings(log: str) -> tuple[float | None, float | None]:
    """(load, total) seconds from whisper-cli's "whisper_print_timings" lines."""
    def find(name: str) -> float | None:
        m = re.search(rf"{name} time =\s*([\d.]+) ms", log)
        return float(m.group(1)) / 1000 if m else None
    return find("load"), find("total")


def exit_text(code: int) -> str:
    # Windows crash codes (e.g. 0xC0000005, access violation) are easier to look up in hex.
    return f"exit code {code} (0x{code & 0xFFFFFFFF:08X})"


def _creationflags(hidden: bool) -> int:
    return NO_WINDOW if hidden else 0


def run(exe: Path, s: Settings, wav: Path, work: Path, *, hidden: bool = True,
        on_tick: Callable[[float], None] | None = None, tick_seconds: float = 30.0) -> RunResult:
    """hidden=False shares the caller's console window, so closing it stops whisper-cli too.
    on_tick(elapsed seconds) is called every tick_seconds while whisper-cli runs."""
    out_prefix = work / "out"
    out_json = out_prefix.with_suffix(".json")
    out_json.unlink(missing_ok=True)  # never read an earlier run's result
    t0 = time.perf_counter()
    proc = subprocess.Popen(command(exe, s, wav, out_prefix, default_threads()),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=_creationflags(hidden))
    while True:
        try:
            output, _ = proc.communicate(timeout=tick_seconds)
            break
        except subprocess.TimeoutExpired:  # still running: report progress, keep waiting
            if on_tick:
                on_tick(time.perf_counter() - t0)
    seconds = time.perf_counter() - t0
    log = output.decode("utf-8", errors="replace")
    if proc.returncode != 0 or not out_json.exists():
        tail = " | ".join(log.strip().splitlines()[-3:])
        raise WhisperFailed(exit_text(proc.returncode) + (f": {tail}" if tail else ""))
    load, total = timings(log)
    return RunResult(parse(out_json.read_bytes()), seconds, device_from_log(log), load, total)
