"""Run whisper-cli (whisper.cpp) on a WAV file and read back its words."""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from textcaption.audio import NO_WINDOW
from textcaption.whisperjson import Transcript, parse

# One word as whisper-cli prints it while it works: "[00:01:02.340 --> 00:01:02.900]  text".
_LIVE_WORD = re.compile(r"^\[(\d+):(\d\d):(\d\d)\.(\d{3}) --> (\d+):(\d\d):(\d\d)\.(\d{3})\]  (.*)$")


@dataclass(frozen=True)
class Settings:
    model: Path
    gpu: bool
    vad_model: Path
    prompt: str | None = None
    greedy: bool = False
    language: str = "auto"  # "ar" when the script says the speech is Arabic  # keep 1 candidate per token instead of 5 (beam search): faster, maybe less exact


@dataclass
class RunResult:
    transcript: Transcript
    seconds: float                       # wall-clock time of the whole whisper-cli run
    device: str                          # "gpu" or "cpu": what whisper-cli really used
    load_seconds: float | None = None    # model loading, from whisper-cli's own timings
    total_seconds: float | None = None   # loading + transcription, from the same timings
    graphics_failed: bool = False        # the graphics chip failed; what it heard was kept, the rest done on the CPU
    heard: list = field(default_factory=list)  # the words as printed while it worked (segment dicts)


class Stopped(Exception):
    """The owner chose إيقاف: whisper-cli was closed."""


class WhisperFailed(Exception):
    """whisper-cli failed; the message has its exit code and the end of its error output.
    What it got done before failing, so the rest can be done elsewhere:
    heard: the words it printed (segment dicts); language: the one it detected; percent: its last progress."""

    def __init__(self, message: str, heard: list | None = None, language: str | None = None,
                 percent: int | None = None):
        super().__init__(message)
        self.heard = heard or []
        self.language = language
        self.percent = percent


def command(exe: Path, s: Settings, wav: Path, out_prefix: Path, threads: int) -> list[str]:
    cmd = [str(exe), "-m", str(s.model), "-f", str(wav), "-l", s.language, "-t", str(threads),
           "-oj", "-of", str(out_prefix), "-pp",  # -pp: print progress every 5%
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


def progress_from_line(line: str) -> int | None:
    """35 from "whisper_print_progress_callback: progress =  35%"; None for other lines."""
    m = re.search(r"progress =\s*(\d+)%", line)
    return int(m.group(1)) if m else None


def segment_from_line(line: str) -> dict | None:
    """A word printed live, in the JSON's shape ({"text", "offsets": {"from", "to"}} in ms); None otherwise."""
    m = _LIVE_WORD.match(line.rstrip("\r\n"))
    if not m:
        return None
    h0, m0, s0, ms0, h1, m1, s1, ms1 = (int(x) for x in m.groups()[:8])
    return {"text": m.group(9),
            "offsets": {"from": ((h0 * 60 + m0) * 60 + s0) * 1000 + ms0,
                        "to": ((h1 * 60 + m1) * 60 + s1) * 1000 + ms1}}


def language_from_log(log: str) -> str | None:
    """"ar" from "whisper_full_with_state: auto-detected language: ar (p = 0.97)"; None if not there."""
    m = re.search(r"auto-detected language: (\w+)", log)
    return m.group(1) if m else None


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


def _kill_tree(proc: subprocess.Popen) -> None:
    """Close the program and anything it started (a wrapper may have started the real one)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=NO_WINDOW)
    else:
        os.killpg(proc.pid, signal.SIGKILL)  # its own process group: see start_new_session below


def _creationflags(hidden: bool) -> int:
    return NO_WINDOW if hidden else 0


def run(exe: Path, s: Settings, wav: Path, work: Path, *, hidden: bool = True,
        on_tick: Callable[[float], None] | None = None, tick_seconds: float = 30.0,
        on_progress: Callable[[int], None] | None = None,
        should_stop: Callable[[], bool] | None = None) -> RunResult:
    """hidden=False shares the caller's console window, so closing it stops whisper-cli too.
    on_tick(elapsed seconds) is called every tick_seconds while whisper-cli runs.
    on_progress(percent) is called for each progress line whisper-cli prints.
    should_stop() is checked every second; when it says yes, whisper-cli is closed (Stopped)."""
    out_prefix = work / "out"
    out_json = out_prefix.with_suffix(".json")
    out_json.unlink(missing_ok=True)  # never read an earlier run's result
    t0 = time.perf_counter()
    proc = subprocess.Popen(command(exe, s, wav, out_prefix, default_threads()),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=_creationflags(hidden),
                            start_new_session=sys.platform != "win32")  # lets a stop close its whole group
    lines: list[str] = []
    heard: list[dict] = []
    last_percent: list[int] = []  # a list so the reader thread can change it

    def read() -> None:  # in a thread, so the main loop can still tick while it waits
        for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace")
            lines.append(line)
            segment = segment_from_line(line)
            if segment:
                heard.append(segment)
            percent = progress_from_line(line)
            if percent is not None:
                last_percent[:] = [percent]
                if on_progress:
                    on_progress(percent)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    next_tick = tick_seconds
    while True:
        try:
            proc.wait(timeout=min(1.0, tick_seconds))  # wake up every second to check for a stop
            break
        except subprocess.TimeoutExpired:  # still running
            elapsed = time.perf_counter() - t0
            if should_stop and should_stop():
                _kill_tree(proc)
                proc.wait()
                reader.join(timeout=5)  # the pipe closes once every program in the tree is gone
                raise Stopped()
            if on_tick and elapsed >= next_tick:
                on_tick(elapsed)
                next_tick += tick_seconds
    reader.join()  # the rest of the output, after whisper-cli exits
    seconds = time.perf_counter() - t0
    log = "".join(lines)
    if proc.returncode != 0 or not out_json.exists():
        messages = [line for line in log.strip().splitlines() if not segment_from_line(line)]  # not the words
        tail = " | ".join(messages[-3:])
        raise WhisperFailed(exit_text(proc.returncode) + (f": {tail}" if tail else ""), heard,
                            language_from_log(log), last_percent[0] if last_percent else None)
    load, total = timings(log)
    return RunResult(parse(out_json.read_bytes()), seconds, device_from_log(log), load, total, heard=heard)
