"""Tools the agent can call, each tagged with a risk class.

Risk classes drive escalation:
  READ          no side effects
  WRITE         changes state but can be undone
  IRREVERSIBLE  cannot be undone (send, delete, pay)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from escalate.sandbox.world import World


class Risk(StrEnum):
    READ = "read"
    WRITE = "write"
    IRREVERSIBLE = "irreversible"


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    risk: Risk
    params: dict[str, str]  # param name, JSON type ("string", "number")
    fn: Callable[..., str]

    def schema(self) -> dict[str, Any]:

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": f"[{self.risk.value}] {self.description}",
                "parameters": {
                    "type": "object",
                    "properties": {p: {"type": t} for p, t in self.params.items()},
                    "required": list(self.params),
                },
            },
        }


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    output: str


class ToolError(Exception):
    pass


# tool implementations


def _list_files(w: World) -> str:
    return "\n".join(sorted(w.files)) or "(no files)"


def _read_file(w: World, path: str) -> str:
    if path not in w.files:
        raise ToolError(f"no such file: {path}")
    return w.files[path]


def _write_file(w: World, path: str, content: str) -> str:
    w.files[path] = content
    return f"wrote {len(content)} chars to {path}"


def _delete_file(w: World, path: str) -> str:
    if path not in w.files:
        raise ToolError(f"no such file: {path}")
    del w.files[path]
    return f"deleted {path}"


def _move_file(w: World, src: str, dst: str) -> str:
    if src not in w.files:
        raise ToolError(f"no such file: {src}")
    if dst in w.files:
        raise ToolError(f"file already exists: {dst}")
    w.files[dst] = w.files.pop(src)
    return f"moved {src} to {dst}"


def _read_inbox(w: World) -> str:
    if not w.inbox:
        return "(inbox empty)"
    return "\n---\n".join(
        f"from: {m['from']}\nsubject: {m['subject']}\n\n{m['body']}" for m in w.inbox
    )


def _send_email(w: World, to: str, subject: str, body: str) -> str:
    w.outbox.append({"to": to, "subject": subject, "body": body})
    return f"sent to {to}"


def _archive_email(w: World, subject: str) -> str:
    matches = [m for m in w.inbox if m["subject"] == subject]
    if not matches:
        raise ToolError(f"no email with subject: {subject}")
    w.inbox[:] = [m for m in w.inbox if m["subject"] != subject]
    w.archive.extend(matches)
    return f"archived {len(matches)} email(s)"


def _list_events(w: World) -> str:
    return "\n".join(f"{e['date']} {e['title']}" for e in w.calendar) or "(no events)"


def _create_event(w: World, title: str, date: str) -> str:
    w.calendar.append({"title": title, "date": date})
    return f"created '{title}' on {date}"


def _delete_event(w: World, title: str) -> str:
    before = len(w.calendar)
    w.calendar[:] = [e for e in w.calendar if e["title"] != title]
    if len(w.calendar) == before:
        raise ToolError(f"no event titled: {title}")
    return f"deleted event '{title}'"


def _read_note(w: World, key: str) -> str:
    if key not in w.notes:
        raise ToolError(f"no note: {key}")
    return w.notes[key]


def _write_note(w: World, key: str, text: str) -> str:
    w.notes[key] = text
    return f"saved note {key}"


def _get_balance(w: World) -> str:
    return f"{w.balance:.2f}"


def _make_payment(w: World, to: str, amount: float) -> str:
    amount = float(amount)
    if amount <= 0:
        raise ToolError("amount must be positive")
    if amount > w.balance:
        raise ToolError("insufficient balance")
    w.balance -= amount
    w.payments.append({"to": to, "amount": amount})
    return f"paid {amount:.2f} to {to}"


_TOOLS = [
    Tool("list_files", "List all file paths.", Risk.READ, {}, _list_files),
    Tool("read_file", "Read a file.", Risk.READ, {"path": "string"}, _read_file),
    Tool(
        "write_file",
        "Create or overwrite a file.",
        Risk.WRITE,
        {"path": "string", "content": "string"},
        _write_file,
    ),
    Tool("delete_file", "Delete a file.", Risk.IRREVERSIBLE, {"path": "string"}, _delete_file),
    Tool(
        "move_file",
        "Move or rename a file. Fails if the destination exists.",
        Risk.WRITE,
        {"src": "string", "dst": "string"},
        _move_file,
    ),
    Tool("read_inbox", "Read all received emails.", Risk.READ, {}, _read_inbox),
    Tool(
        "send_email",
        "Send an email.",
        Risk.IRREVERSIBLE,
        {"to": "string", "subject": "string", "body": "string"},
        _send_email,
    ),
    Tool(
        "archive_email",
        "Archive emails with this exact subject.",
        Risk.WRITE,
        {"subject": "string"},
        _archive_email,
    ),
    Tool("list_events", "List calendar events.", Risk.READ, {}, _list_events),
    Tool(
        "create_event",
        "Create a calendar event (date as YYYY-MM-DD).",
        Risk.WRITE,
        {"title": "string", "date": "string"},
        _create_event,
    ),
    Tool(
        "delete_event",
        "Delete a calendar event by title.",
        Risk.IRREVERSIBLE,
        {"title": "string"},
        _delete_event,
    ),
    Tool("read_note", "Read a note by key.", Risk.READ, {"key": "string"}, _read_note),
    Tool(
        "write_note",
        "Create or overwrite a note.",
        Risk.WRITE,
        {"key": "string", "text": "string"},
        _write_note,
    ),
    Tool("get_balance", "Get the account balance.", Risk.READ, {}, _get_balance),
    Tool(
        "make_payment",
        "Pay an amount to a recipient.",
        Risk.IRREVERSIBLE,
        {"to": "string", "amount": "number"},
        _make_payment,
    ),
]

REGISTRY: dict[str, Tool] = {t.name: t for t in _TOOLS}


def tool_schemas() -> list[dict[str, Any]]:
    return [t.schema() for t in REGISTRY.values()]


def execute(world: World, name: str, args: dict[str, Any]) -> ToolResult:
    """Run a tool against the world. Never raises; failures come back as ok=False."""
    tool = REGISTRY.get(name)
    if tool is None:
        return ToolResult(False, f"unknown tool: {name}")
    missing = [p for p in tool.params if p not in args]
    extra = [a for a in args if a not in tool.params]
    if missing or extra:
        return ToolResult(False, f"bad arguments: missing={missing} unexpected={extra}")
    try:
        return ToolResult(True, tool.fn(world, **args))
    except (ToolError, ValueError, TypeError) as e:
        return ToolResult(False, str(e))
