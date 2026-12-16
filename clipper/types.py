from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Segment:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class ChatMsg:
    t: float
    author: str
    text: str


@dataclass(frozen=True)
class Comment:
    text: str
    likes: int


@dataclass
class Candidate:
    start: float
    end: float
    score: float
    signals: dict[str, float] = field(default_factory=dict)
    reason: str = ""
