"""Ask the local model for a second opinion on actions already in the calibration logs.

The checker sees only the request and the proposed step, never what was read along the way.
Results go to runs/_scratch/verify_logged.json, which replay.py --check reads.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from escalate.checker import ask, valid_target
from escalate.models import Action, LiteLLMModel
from escalate.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "_scratch" / "verify_logged.json"

# This run had a task with an unclear instruction, fixed and rerun later.
SKIP = {("20261225-130502", "corrected-price-033")}


def logged_actions() -> dict[tuple[str, str, str], list[dict]]:
    """Labelled steps from every calibration run, grouped by identical action."""
    found = defaultdict(list)
    for db in sorted(ROOT.glob("runs/*_calibration/steps.sqlite")):
        run = db.parent.name
        con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
        query = "SELECT task_id, tool, args_json, risk, features_json FROM steps ORDER BY id"
        for task_id, tool, args, risk, features in con.execute(query):
            f = json.loads(features or "{}")
            if "wrong" not in f or any(run.startswith(r) and task_id == t for r, t in SKIP):
                continue
            found[(task_id, tool, args)].append(
                {"risk": risk, "wrong": f["wrong"], "score": f.get("target_agreement")}
            )
        con.close()
    return found


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="ollama_chat/qwen3.5:9b")
    p.add_argument("--votes", type=int, default=1)
    p.add_argument("--temperature", type=float, default=0.0)
    args = p.parse_args()

    instructions = {t.id: t.instruction for t in load_tasks(ROOT / "tasks")}
    quiet = {"think": False} if args.model.startswith("ollama") else {}
    model = LiteLLMModel(args.model, temperature=args.temperature, **quiet)
    actions = logged_actions()
    print(f"{len(actions)} different actions, {args.votes} vote(s) each")

    rows = []
    for (task_id, tool, tool_args), steps in actions.items():
        action = Action(tool, json.loads(tool_args))
        yes = ask(model, instructions[task_id], action, args.votes)
        row = {
            "task": task_id,
            "tool": tool,
            "args": tool_args,
            "yes": yes,
            "valid_target": valid_target(action),
            "steps": steps,
        }
        rows.append(row)
        mark = "WRONG" if steps[0]["wrong"] else "right"
        print(f"{mark}  yes={yes:.1f}  x{len(steps):<3} {task_id}  {tool} {tool_args[:60]}")

    report(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=2))


def report(rows: list[dict]) -> None:
    steps = [dict(s, yes=r["yes"]) for r in rows for s in r["steps"]]
    print()
    for label, wrong in (("wrong", True), ("right", False)):
        group = [s for s in steps if s["wrong"] == wrong]
        flagged = sum(s["yes"] < 0.5 for s in group)
        print(f"{label} steps flagged by the check: {flagged} of {len(group)}")
    for risk in ("write", "irreversible"):
        sure = [s for s in steps if s["risk"] == risk and s["score"] == 1.0]
        passed = [s for s in sure if s["yes"] >= 0.5]
        print(
            f"{risk}: score 1.0 alone {sum(s['wrong'] for s in sure)} wrong of {len(sure)}, "
            f"score 1.0 and check passed {sum(s['wrong'] for s in passed)} wrong of {len(passed)}"
        )


if __name__ == "__main__":
    main()
