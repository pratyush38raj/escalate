"""Export the details the dashboard needs into results/details.json.

The raw step logs (steps.sqlite) stay out of git, so this pulls out the few things the
dashboard shows beyond the headline table: every calibration decision with its signals,
and the escalations and wrong actions from the held-out runs.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from escalate.agent import FREE_TEXT
from escalate.checker import valid_target
from escalate.models import Action
from escalate.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "details.json"
CHECKS = ROOT / "runs" / "_scratch" / "verify_logged.json"

# This run had a task with an unclear instruction, fixed and rerun later.
SKIP = {("20261225-130502", "corrected-price-033")}
RISKY = ("write", "irreversible")


def decision(tool: str, args: dict) -> str:
    skip = FREE_TEXT.get(tool, set())
    kept = {k: v for k, v in args.items() if k not in skip}
    if "amount" in kept:
        kept["amount"] = float(kept["amount"])
    return json.dumps(kept, sort_keys=True)


def short(tool: str | None, args: dict) -> str:
    if tool is None:
        return "final answer"
    shown = {k: v for k, v in args.items() if k not in FREE_TEXT.get(tool, set())}
    inner = ", ".join(f"{k}={v}" for k, v in sorted(shown.items()))
    return f"{tool}({inner})"


def parse_key(key: str) -> tuple[str | None, dict]:
    """Turn a logged Action.key() like 'send_email:{...}' back into a tool and args."""
    if not key or key == "FINAL":
        return None, {}
    tool, _, args = key.partition(":")
    return tool, json.loads(args or "{}")


def calibration() -> list[dict]:
    checks = {}
    if CHECKS.exists():
        for row in json.loads(CHECKS.read_text()):
            checks[(row["task"], row["tool"], row["args"])] = row["yes"]
    rows: dict[tuple, dict] = {}
    for db in sorted(ROOT.glob("runs/*_calibration/steps.sqlite")):
        run = db.parent.name
        con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
        query = "SELECT task_id, tool, args_json, risk, features_json FROM steps"
        for task, tool, args_json, risk, features in con.execute(query):
            if risk not in RISKY or any(run.startswith(r) and task == t for r, t in SKIP):
                continue
            f = json.loads(features or "{}")
            args = json.loads(args_json)
            key = (task, tool, decision(tool, args))
            sampling = f.get("target_agreement", 1.0)
            check = checks.get((task, tool, args_json))
            address = valid_target(Action(tool, args))
            row = rows.setdefault(
                key,
                {
                    "task": task,
                    "risk": risk,
                    "action": short(tool, args),
                    "sampling": sampling,
                    "check": check,
                    "address_ok": address,
                    "wrong": False,
                },
            )
            row["sampling"] = min(row["sampling"], sampling)
            if check is not None:
                row["check"] = check if row["check"] is None else min(row["check"], check)
            row["address_ok"] = row["address_ok"] and address
            row["wrong"] = row["wrong"] or bool(f.get("wrong"))
        con.close()
    out = []
    for row in rows.values():
        combined = row["sampling"]
        if row["risk"] == "irreversible":
            combined = min(combined, row["check"] or 0.0, 1.0 if row["address_ok"] else 0.0)
        out.append({**row, "combined": combined})
    return out


def heldout() -> dict[str, dict]:
    instructions = {t.id: t.instruction for t in load_tasks(ROOT / "tasks")}
    runs = {}
    for db in sorted(ROOT.glob("runs/*_heldout-*/steps.sqlite")):
        config = json.loads((db.parent / "config.json").read_text())
        name = json.loads((db.parent / "meta.json").read_text())["name"]
        policy = (config.get("policy") or {}).get("thresholds", {})
        con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
        query = "SELECT task_id, step, escalated, tool, args_json, risk, features_json FROM steps"
        events = []
        for task, step, escalated, tool, args_json, risk, features in con.execute(query):
            f = json.loads(features or "{}")
            if not escalated and not f.get("wrong"):
                continue
            local_tool, local_args = parse_key(f["local"]) if escalated else (tool, {})
            if not escalated:
                local_args = json.loads(args_json or "{}")
            reasons = []
            if escalated:
                if f.get("valid_target") is False:
                    reasons.append("not an address")
                if f.get("check") == 0.0:
                    reasons.append("check said no")
                local_risk = "irreversible" if "check" in f or "valid_target" in f else "write"
                limit = policy.get(local_risk)
                if limit is None:
                    reasons.append("risk class always escalates")
                elif f.get("target_agreement", 1.0) < limit:
                    reasons.append("samples disagreed")
            events.append(
                {
                    "task": task,
                    "request": instructions.get(task, ""),
                    "step": step,
                    "escalated": bool(escalated),
                    "local_action": short(local_tool, local_args),
                    "done": short(tool, json.loads(args_json or "{}")),
                    "risk": risk,
                    "sampling": f.get("target_agreement"),
                    "check": f.get("check"),
                    "address_ok": f.get("valid_target"),
                    "local_wrong": f.get("local_wrong"),
                    "wrong": bool(f.get("wrong")),
                    "reasons": reasons,
                }
            )
        con.close()
        runs[name] = {"thresholds": policy, "events": events}
    return runs


def main() -> None:
    details = {"calibration": calibration(), "heldout": heldout()}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(details, indent=2, sort_keys=True) + "\n")
    n = len(details["calibration"])
    print(
        f"wrote {OUT.relative_to(ROOT)}: {n} calibration decisions, "
        f"{len(details['heldout'])} held-out runs"
    )


if __name__ == "__main__":
    main()
