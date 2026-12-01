"""Small shared types. All times are in seconds from the start of the audio."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Line:
    """One caption: shown from start to end."""
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Paragraph:
    start: float
    text: str
