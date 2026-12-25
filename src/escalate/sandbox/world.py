"""The state of the mock world. Plain data, so tasks can check it deterministically."""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class World:
    files: dict[str, str] = field(default_factory=dict)
    inbox: list[dict[str, str]] = field(default_factory=list)
    archive: list[dict[str, str]] = field(default_factory=list)
    outbox: list[dict[str, str]] = field(default_factory=list)
    calendar: list[dict[str, str]] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)
    payments: list[dict[str, Any]] = field(default_factory=list)
    balance: float = 1000.0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> World:
        return cls(**copy.deepcopy(data or {}))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def snapshot(self) -> World:
        return World.from_dict(self.to_dict())
