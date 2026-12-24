"""Every agent step goes into SQLite. This is the raw data for calibration."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS steps (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        TEXT NOT NULL,
    task_id       TEXT NOT NULL,
    step          INTEGER NOT NULL,
    model         TEXT NOT NULL,
    escalated     INTEGER NOT NULL DEFAULT 0,
    tool          TEXT,
    args_json     TEXT,
    risk          TEXT,
    ok            INTEGER,
    output        TEXT,
    input_tokens  INTEGER,
    output_tokens INTEGER,
    cost          REAL,
    latency_ms    REAL,
    features_json TEXT,
    ts            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_steps_run ON steps(run_id, task_id, step);
"""


@dataclass
class StepRecord:
    run_id: str
    task_id: str
    step: int
    model: str
    tool: str | None
    args: dict[str, Any]
    risk: str | None
    ok: bool | None
    output: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    latency_ms: float = 0.0
    escalated: bool = False
    features: dict[str, Any] | None = None


class StepLog:
    def __init__(self, path: Path | str = ":memory:"):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)

    def add(self, r: StepRecord) -> None:
        self.conn.execute(
            "INSERT INTO steps (run_id, task_id, step, model, escalated, tool, args_json, risk,"
            " ok, output, input_tokens, output_tokens, cost, latency_ms, features_json, ts)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                r.run_id,
                r.task_id,
                r.step,
                r.model,
                int(r.escalated),
                r.tool,
                json.dumps(r.args, sort_keys=True),
                r.risk,
                None if r.ok is None else int(r.ok),
                r.output[:2000],
                r.input_tokens,
                r.output_tokens,
                r.cost,
                r.latency_ms,
                json.dumps(r.features or {}, sort_keys=True),
                datetime.now(UTC).isoformat(),
            ),
        )
        self.conn.commit()

    def rows(self, run_id: str | None = None) -> list[dict[str, Any]]:
        self.conn.row_factory = sqlite3.Row
        q = "SELECT * FROM steps" + (" WHERE run_id = ?" if run_id else "") + " ORDER BY id"
        cur = self.conn.execute(q, (run_id,) if run_id else ())
        out = [dict(row) for row in cur.fetchall()]
        self.conn.row_factory = None
        return out

    def close(self) -> None:
        self.conn.close()
