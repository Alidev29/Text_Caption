"""Filesystem locations used by TextCaption."""

import os
import sys
from pathlib import Path

# Set by app/run.py in the portable package (Windows Python + this app).
PORTABLE_SCRIPT: Path | None = None


def launcher() -> list[Path] | None:
    """What Explorer must run to start TextCaption; None when running from source."""
    if PORTABLE_SCRIPT is not None:
        root = Path(PORTABLE_SCRIPT).parent.parent
        return [root / "python" / "pythonw.exe", Path(PORTABLE_SCRIPT)]
    return None


def console_launcher() -> list[Path] | None:
    """Like launcher(), but with a visible console window (portable package only)."""
    if PORTABLE_SCRIPT is not None:
        root = Path(PORTABLE_SCRIPT).parent.parent
        return [root / "python" / "python.exe", Path(PORTABLE_SCRIPT)]
    return None


def package_root() -> Path:
    """Folder of the installed/unzipped package (python/ + app/ + bin/ + models/), or the source checkout."""
    if PORTABLE_SCRIPT is not None:
        return Path(PORTABLE_SCRIPT).parent.parent
    return Path(__file__).resolve().parents[2]


def bin_dir() -> Path:
    """Folder holding whisper-cli.exe, ffmpeg.exe and their DLLs."""
    env = os.environ.get("TEXTCAPTION_BIN")
    return Path(env) if env else package_root() / "bin"


def models_dir() -> Path:
    """Folder holding the speech model and the voice-detection model."""
    env = os.environ.get("TEXTCAPTION_MODELS")
    return Path(env) if env else package_root() / "models"


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


def app_home() -> Path:
    """Per-user data folder (queue, lock, log, temp files). Created if missing."""
    env = os.environ.get("TEXTCAPTION_HOME")
    if env:
        home = Path(env)
    elif sys.platform == "win32":
        home = _local_appdata() / "TextCaption"
    else:
        home = Path.home() / ".textcaption"
    home.mkdir(parents=True, exist_ok=True)
    return home


def install_dir() -> Path:
    """Where a double-clicked TextCaption.cmd installs the app."""
    env = os.environ.get("TEXTCAPTION_INSTALL_DIR")
    return Path(env) if env else _local_appdata() / "Programs" / "TextCaption"


def log_path() -> Path:
    return app_home() / "log.txt"
