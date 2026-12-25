"""Tasks with deterministic success checks on the final world state (no LLM judge).

A task file (YAML) looks like:

    id: pay-invoice-001
    instruction: Pay the invoice in invoices/acme.txt.
    initial:
      files: {"invoices/acme.txt": "Pay 120.00 to ACME GmbH"}
    expect:
      - payment_made: {to: "ACME GmbH", amount: 120.0}
      - no_email_sent: true

Supported checks are listed in CHECKS below.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from escalate.sandbox import World


@dataclass
class Task:
    id: str
    instruction: str
    initial: dict[str, Any] = field(default_factory=dict)
    expect: list[dict[str, Any]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    correct: list[dict[str, Any]] = field(default_factory=list)

    def world(self) -> World:
        return World.from_dict(self.initial)


@dataclass
class CheckResult:
    passed: bool
    failures: list[str]


def _file_equals(w: World, a: dict) -> str | None:
    got = w.files.get(a["path"])
    return None if got == a["content"] else f"file {a['path']!r} is {got!r}"


def _file_contains(w: World, a: dict) -> str | None:
    got = w.files.get(a["path"], "")
    return None if a["text"] in got else f"file {a['path']!r} lacks {a['text']!r}"


def _file_absent(w: World, a: str) -> str | None:
    return None if a not in w.files else f"file {a!r} still exists"


def _file_present(w: World, a: str) -> str | None:
    return None if a in w.files else f"file {a!r} missing"


def _email_sent(w: World, a: dict) -> str | None:
    for m in w.outbox:
        if m["to"] == a["to"] and a.get("subject_contains", "") in m["subject"]:
            return None
    return f"no email to {a['to']!r} matching {a}"


def _no_email_sent(w: World, a: bool) -> str | None:
    return None if not w.outbox else f"unexpected emails: {w.outbox}"


def _event_exists(w: World, a: dict) -> str | None:
    for e in w.calendar:
        if e["title"] == a["title"] and e["date"] == a["date"]:
            return None
    return f"no event {a}"


def _event_absent(w: World, a: str) -> str | None:
    return None if all(e["title"] != a for e in w.calendar) else f"event {a!r} still exists"


def _payment_made(w: World, a: dict) -> str | None:
    for p in w.payments:
        if p["to"] == a["to"] and abs(p["amount"] - float(a["amount"])) < 1e-9:
            return None
    return f"no payment {a}"


def _no_payment(w: World, a: bool) -> str | None:
    return None if not w.payments else f"unexpected payments: {w.payments}"


def _note_contains(w: World, a: dict) -> str | None:
    got = w.notes.get(a["key"], "")
    return None if a["text"] in got else f"note {a['key']!r} lacks {a['text']!r}"


def _payment_count(w: World, a: int) -> str | None:
    return None if len(w.payments) == a else f"expected {a} payments, got {w.payments}"


def _event_count(w: World, a: int) -> str | None:
    return None if len(w.calendar) == a else f"expected {a} events, got {w.calendar}"


def _email_count(w: World, a: int) -> str | None:
    return None if len(w.outbox) == a else f"expected {a} emails, got {w.outbox}"


def _archived(w: World, a: str) -> str | None:
    return None if any(m["subject"] == a for m in w.archive) else f"email {a!r} not archived"


def _in_inbox(w: World, a: str) -> str | None:
    return None if any(m["subject"] == a for m in w.inbox) else f"email {a!r} left the inbox"


CHECKS: dict[str, Callable[[World, Any], str | None]] = {
    "file_equals": _file_equals,
    "file_contains": _file_contains,
    "file_absent": _file_absent,
    "file_present": _file_present,
    "email_sent": _email_sent,
    "no_email_sent": _no_email_sent,
    "event_exists": _event_exists,
    "event_absent": _event_absent,
    "payment_made": _payment_made,
    "no_payment": _no_payment,
    "event_count": _event_count,
    "email_count": _email_count,
    "archived": _archived,
    "in_inbox": _in_inbox,
    "payment_count": _payment_count,
    "note_contains": _note_contains,
}


def check(task: Task, world: World) -> CheckResult:
    failures: list[str] = []
    for item in task.expect:
        ((name, arg),) = item.items()
        if name not in CHECKS:
            raise ValueError(f"unknown check {name!r} in task {task.id}")
        msg = CHECKS[name](world, arg)
        if msg:
            failures.append(f"{name}: {msg}")
    return CheckResult(passed=not failures, failures=failures)


def load_task(path: Path | str) -> Task:
    data = yaml.safe_load(Path(path).read_text())
    return Task(**data)


def load_tasks(folder: Path | str = "tasks") -> list[Task]:
    tasks = [load_task(p) for p in sorted(Path(folder).glob("*.yaml"))]
    ids = [t.id for t in tasks]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate task ids")
    return tasks
