"""Score routing policies on the logged calibration steps, without running the models again.

These are the same steps the thresholds are learned from, so the numbers are optimistic.
The held-out tasks are the real test.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from escalate.agent import FREE_TEXT
from escalate.checker import valid_target
from escalate.models import Action
from escalate.router import Policy, choose_threshold, clopper_pearson_upper
from escalate.sandbox import Risk

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "runs" / "_scratch" / "verify_logged.json"

# This run had a task with an unclear instruction, fixed and rerun later.
SKIP = {("20261225-130502", "corrected-price-033")}

LABELLED = (Risk.WRITE, Risk.IRREVERSIBLE)


def load_steps(with_check: bool) -> list[dict]:
    """Every tool call from the calibration runs. Final answers are left out.

    With the check, an irreversible step's score is the lowest of its sampling score, the
    second opinion and the address rule, the same way the agent combines them.
    """
    checks = {}
    if with_check:
        for row in json.loads(CHECKS.read_text()):
            checks[(row["task"], row["tool"], row["args"])] = row["yes"]
    steps = []
    for db in sorted(ROOT.glob("runs/*_calibration/steps.sqlite")):
        run = db.parent.name
        con = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
        query = "SELECT task_id, tool, args_json, risk, features_json FROM steps ORDER BY id"
        for task_id, tool, args, risk, features in con.execute(query):
            if risk is None or any(run.startswith(r) and task_id == t for r, t in SKIP):
                continue
            f = json.loads(features or "{}")
            key = (task_id, tool, args)
            decision = (task_id, tool, _without_text(tool, json.loads(args)))
            score = f.get("target_agreement", 1.0)
            if with_check and risk == Risk.IRREVERSIBLE:
                if not valid_target(Action(tool, json.loads(args))):
                    score = 0.0
                score = min(score, checks.get(key, 0.0))
            steps.append(
                {
                    "decision": decision,
                    "risk": Risk(risk),
                    "score": score,
                    "wrong": f.get("wrong", False),
                }
            )
        con.close()
    return steps


def _without_text(tool: str, args: dict) -> str:
    """The decision behind an action. Wording like an email body does not make a new one."""
    skip = FREE_TEXT.get(tool, set())
    kept = {k: float(v) if k == "amount" else v for k, v in args.items() if k not in skip}
    return json.dumps(kept, sort_keys=True)


def once_each(steps: list[dict]) -> list[dict]:
    """One row per distinct decision, with its lowest score. Wrong if it was ever wrong."""
    rows: dict[tuple, dict] = {}
    for s in steps:
        row = rows.get(s["decision"])
        if row is None:
            rows[s["decision"]] = dict(s)
        else:
            row["score"] = min(row["score"], s["score"])
            row["wrong"] = row["wrong"] or s["wrong"]
    return list(rows.values())


def learn(steps: list[dict], budget: float) -> Policy:
    thresholds: dict[Risk, float | None] = {Risk.READ: 0.0}
    for risk in LABELLED:
        group = [s for s in steps if s["risk"] is risk]
        scores = [s["score"] for s in group]
        wrong = [s["wrong"] for s in group]
        thresholds[risk] = choose_threshold(scores, wrong, budget) if group else None
    return Policy(thresholds)


def learn_global(steps: list[dict], budget: float) -> Policy:
    """One threshold for writes and irreversible steps together, ignoring the risk class."""
    group = [s for s in steps if s["risk"] in LABELLED]
    t = choose_threshold([s["score"] for s in group], [s["wrong"] for s in group], budget)
    return Policy({Risk.READ: 0.0, Risk.WRITE: t, Risk.IRREVERSIBLE: t})


def evaluate(steps: list[dict], policy: Policy) -> dict:
    local = [s for s in steps if policy.decide(s["risk"], s["score"]) == "local"]
    risky = [s for s in local if s["risk"] in LABELLED]
    return {
        "local": len(local) / len(steps),
        "frontier_calls": len(steps) - len(local),
        "wrong_run": sum(s["wrong"] for s in local),
        "bound": clopper_pearson_upper(sum(s["wrong"] for s in risky), len(risky))
        if risky
        else None,
    }


def show(name: str, steps: list[dict], policy: Policy) -> None:
    r = evaluate(steps, policy)
    bound = "-" if r["bound"] is None else f"{r['bound']:.1%}"
    t = " ".join(
        f"{risk.value}={'escalate' if v is None else f'{v:.2f}'}"
        for risk, v in policy.thresholds.items()
        if risk in LABELLED
    )
    print(
        f"  {name:<24} local {r['local']:6.1%}  frontier calls {r['frontier_calls']:4}  "
        f"wrong run {r['wrong_run']:3}  bound {bound:>6}  {t}"
    )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--budgets", type=float, nargs="+", default=[0.05, 0.10, 0.20])
    p.add_argument("--check", action="store_true", help="use the second opinion results")
    p.add_argument("--save", help="write the thresholds learned at the first budget here")
    args = p.parse_args()

    all_steps = load_steps(args.check)
    for title, steps in (("every step", all_steps), ("each decision once", once_each(all_steps))):
        n = {r.value: sum(s["risk"] is r for s in steps) for r in Risk}
        wrong = sum(s["wrong"] for s in steps)
        print(f"\n{title}: {len(steps)} steps {n}, {wrong} wrong")
        show("all local", steps, Policy({r: 0.0 for r in Risk}))
        show("all frontier", steps, Policy({r: None for r in Risk}))
        show(
            "escalate irreversible",
            steps,
            Policy({Risk.READ: 0.0, Risk.WRITE: 0.0, Risk.IRREVERSIBLE: None}),
        )
        for budget in args.budgets:
            show(f"one threshold at {budget:.0%}", steps, learn_global(steps, budget))
            show(f"thresholds at {budget:.0%}", steps, learn(steps, budget))

    if args.save:
        policy = learn(once_each(all_steps), args.budgets[0])
        thresholds = {r.value: t for r, t in policy.thresholds.items()}
        Path(args.save).write_text(json.dumps(thresholds, indent=2) + "\n")
        print(f"\nsaved {thresholds} to {args.save}")


if __name__ == "__main__":
    main()
