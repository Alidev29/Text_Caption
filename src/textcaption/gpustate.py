"""Remember that the graphics chip failed on this PC, so the next files go straight to the CPU."""

import json
import time
from pathlib import Path

GPU_RETRY_DAYS = 7  # try the graphics chip again after this (a driver update may have fixed it)
STATE_FILE = "gpu.json"


def gpu_allowed(home: Path, now: float | None = None) -> bool:
    try:
        failed_at = float(json.loads((home / STATE_FILE).read_text("utf-8"))["failed_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return True  # no failure remembered (or the file is unreadable): try the graphics chip
    now = time.time() if now is None else now
    return now - failed_at > GPU_RETRY_DAYS * 86400


def remember_failure(home: Path, reason: str, now: float | None = None) -> None:
    home.mkdir(parents=True, exist_ok=True)
    state = {"failed_at": time.time() if now is None else now, "reason": reason}
    (home / STATE_FILE).write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def forget(home: Path) -> None:
    (home / STATE_FILE).unlink(missing_ok=True)
