"""Find the bundled command-line tools (ffmpeg, whisper-cli)."""

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from textcaption import paths

EXE = ".exe" if sys.platform == "win32" else ""


@dataclass(frozen=True)
class Tools:
    ffmpeg: Path
    whisper_cli: Path


class ToolMissing(Exception):
    def __init__(self, name: str):
        super().__init__(f"{name} not found")
        self.name = name


def _find(folder: Path, name: str, use_path: bool) -> Path:
    own = folder / f"{name}{EXE}"
    if own.is_file():
        return own
    found = shutil.which(name) if use_path else None  # running from source: use the system ffmpeg
    if found:
        return Path(found)
    raise ToolMissing(name)


def find_tools(folder: Path | None = None) -> Tools:
    folder = folder or paths.bin_dir()
    env_wc = os.environ.get("TEXTCAPTION_WHISPER_CLI")  # tests use a fake whisper-cli
    whisper_cli = Path(env_wc) if env_wc else _find(folder, "whisper-cli", use_path=False)
    if not whisper_cli.is_file():
        raise ToolMissing("whisper-cli")
    return Tools(_find(folder, "ffmpeg", True), whisper_cli)
