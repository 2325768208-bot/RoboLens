"""Public, UI-independent values used by the reader and scanner."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Video:
    path: Path
    start: float
    stop: float


@dataclass(frozen=True)
class Episode:
    number: int
    start: int                 # Global frame interval [start, stop)
    stop: int
    length: int
    path: Path
    tasks: tuple[str, ...]
    videos: dict[str, Video]


@dataclass(frozen=True)
class Finding:
    rule: str
    location: str
    detail: str
    suggestion: str
    severity: str = "ERROR"


@dataclass
class Report:
    # Bound memory even if the same failure occurs in millions of frames.
    counts: Counter[str] = field(default_factory=Counter)
    examples: list[Finding] = field(default_factory=list)
    skipped: set[str] = field(default_factory=set)
    rows_read: int = 0
    shards_read: int = 0

    def error(self, rule: str, where: str, detail: str, suggestion: str) -> None:
        self.counts[rule] += 1
        if self.counts[rule] <= 8:
            self.examples.append(Finding(rule, where, detail, suggestion))

    @property
    def total(self) -> int:
        return sum(self.counts.values())
