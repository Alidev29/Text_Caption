"""Which files we accept (same list as AudioClean)."""

from dataclasses import dataclass
from pathlib import Path

AUDIO_EXTS = frozenset({".wav", ".flac", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".amr"})
VIDEO_EXTS = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".3gp", ".webm"})
SUPPORTED_EXTS = AUDIO_EXTS | VIDEO_EXTS
