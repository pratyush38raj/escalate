"""Score the held-out runs against ADR 0007.

Reads every official run named heldout-* and prints one row per policy. Also writes
results/heldout_summary.json, a small committed file the dashboard reads, because the
raw step logs (steps.sqlite) stay out of git. A step counts as
local when the local model proposed it and it was not escalated. Each decision counts once,
ignoring wording, and is wrong if it was ever wrong.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
from collections import Counter
from pathlib import Path

from escalate.agent import FREE_TEXT
from escalate.router import clopper_pearson_upper
from escalate.sandbox import execute
from escalate.tasks import check, load_tasks

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "heldout_summary.json"
STEPS = ROOT / "results" / "heldout_steps.json"
FROZEN = "033026c"
BUDGET = 0.10
RISKY = ("write", "irreversible")


def same_code(sha: str) -> str:
    """Whether a run's commit has the frozen code. Only run results and this script may differ."""
    try:
        ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", FROZEN, sha], cwd=ROOT, capture_output=True
        )
        diff = subprocess.run(
            [
                "git",
                "diff",
                "--quiet",
                FROZEN,
                sha,
                "--",
                ".",
                ":(exclude)runs",
                ":(exclude)scripts",
            ],
            cwd=ROOT,
            capture_output=True,
        )
    except FileNotFoundError:
        return "?"
    return "yes" if ancestor.returncode == 0 and diff.returncode == 0 else "NO"


def decision(task: str, tool: str, args: str) -> tuple:
    skip = FREE_TEXT.get(tool, set())
    kept = {k: v for k, v in json.loads(args).items() if k not in skip}
    if "amount" in kept:
        kept["amount"] = float(kept["amount"])
    return task, tool, json.dumps(kept, sort_keys=True)


def score(run: Path) -> dict:
    config = json.loads((run / "config.json").read_text())
    meta = json.loads((run / "meta.json").read_text())
    metrics = json.loads((run / "metrics.json").read_text())
    local_model = config["model"]
    con = sqlite3.connect(f"file:{run / 'steps.sqlite'}?immutable=1", uri=True)
    rows = con.execute(
        "SELECT task_id, model, escalated, tool, args_json, risk, features_json FROM steps"
    ).fetchall()
    con.close()

    calls_to_claude = 0
    wrong_run = 0
    stopped = 0
    local: dict[tuple, bool] = {}
    irreversible: dict[tuple, bool] = {}
    by_risk = {r: {"steps": 0, "to_claude": 0} for r in ("read", "write", "irreversible")}
    for task, model, escalated, tool, args, risk, features in rows:
        f = json.loads(features or "{}")
        on_frontier = escalated or model != local_model or "anthropic/" in local_model
        calls_to_claude += bool(on_frontier)
        if risk in by_risk:
            by_risk[risk]["steps"] += 1
            by_risk[risk]["to_claude"] += bool(on_frontier)
        stopped += bool(f.get("local_wrong"))
        if risk not in RISKY:
            continue
        wrong_run += bool(f.get("wrong"))
        if not on_frontier:
            key = decision(task, tool, args)
            local[key] = local.get(key, False) or bool(f.get("wrong"))
            if risk == "irreversible":
                irreversible[key] = local[key]

    n, wrong = len(local), sum(local.values())
    return {
        "name": meta["name"],
        "run": run.name,
        "passed_n": metrics["passed"],
        "tasks_n": metrics["tasks"],
        "by_risk": by_risk,
        "code": same_code(meta["git"]["sha"]),
        "passed": f"{metrics['passed']}/{metrics['tasks']}",
        "cost": meta["cost"],
        "steps": len(rows),
        "claude": calls_to_claude,
        "local_decisions": n,
        "local_wrong": wrong,
        "rate": wrong / n if n else None,
        "bound": clopper_pearson_upper(wrong, n) if n else None,
        "irr": f"{sum(irreversible.values())}/{len(irreversible)}",
        "wrong_run": wrong_run,
        "stopped": stopped,
    }


def _short(text: str, limit: int = 140) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def export_steps(run: Path, tasks: dict) -> dict:
    """Every step of a run, slimmed down for the dashboard, plus each task's outcome.

    The outcome is recomputed by replaying the logged actions on a fresh copy of the
    task's world and running the same deterministic check the agent used.
    """
    config = json.loads((run / "config.json").read_text())
    local_model = config["model"]
    con = sqlite3.connect(f"file:{run / 'steps.sqlite'}?immutable=1", uri=True)
    rows = con.execute(
        "SELECT task_id, step, model, escalated, tool, args_json, risk, ok, cost, features_json "
        "FROM steps ORDER BY id"
    ).fetchall()
    con.close()
    steps, worlds = [], {}
    for task_id, step, model, escalated, tool, args_json, risk, ok, cost, features in rows:
        f = json.loads(features or "{}")
        args = json.loads(args_json or "{}")
        if tool and task_id in tasks:
            world = worlds.setdefault(task_id, tasks[task_id].world())
            execute(world, tool, args)
        on_frontier = escalated or model != local_model or "anthropic/" in local_model
        steps.append(
            {
                "task": task_id,
                "step": step,
                "by": "claude" if on_frontier else "local",
                "tool": tool,
                "args": {k: _short(v, 80) if isinstance(v, str) else v for k, v in args.items()},
                "risk": risk,
                "ok": None if ok is None else bool(ok),
                "cost": cost,
                "agreement": f.get("agreement"),
                "samples": [[_short(k), n] for k, n in Counter(f.get("samples", [])).most_common()],
                "check": f.get("check"),
                "valid_target": f.get("valid_target"),
                "local": _short(f["local"]) if "local" in f else None,
                "local_wrong": f.get("local_wrong"),
                "wrong": f.get("wrong"),
            }
        )
    outcome = {}
    for task_id in sorted({s["task"] for s in steps}):
        task = tasks.get(task_id)
        if task is None:
            continue
        verdict = check(task, worlds.get(task_id, task.world()))
        outcome[task_id] = {"passed": verdict.passed, "failures": verdict.failures}
    return {"steps": steps, "outcome": outcome}


def main() -> None:
    runs = sorted(p for p in ROOT.glob("runs/*_heldout-*") if (p / "steps.sqlite").exists())
    if not runs:
        print("no held-out runs yet")
        return
    head = (
        f"{'run':<18} {'code':>4} {'passed':>7} {'cost':>7} {'steps':>5} {'claude':>6} "
        f"{'local w/i':>9} {'wrong':>5} {'rate':>6} {'bound':>6} {'irr':>6} {'wrong run':>9} "
        f"{'stopped':>7}"
    )
    print(head)
    results = {}
    for run in runs:
        r = score(run)
        results[r["name"]] = r
        rate = "-" if r["rate"] is None else f"{r['rate']:.1%}"
        bound = "-" if r["bound"] is None else f"{r['bound']:.1%}"
        print(
            f"{r['name']:<18} {r['code']:>4} {r['passed']:>7} {r['cost']:>7.3f} {r['steps']:>5} "
            f"{r['claude']:>6} {r['local_decisions']:>9} {r['local_wrong']:>5} {rate:>6} "
            f"{bound:>6} {r['irr']:>6} {r['wrong_run']:>9} {r['stopped']:>7}"
        )
    print("\nlocal w/i: write and irreversible decisions run locally, each counted once")
    print("irr: wrong / total among the irreversible ones")
    print("stopped: escalated steps where the local model's own action would have been wrong")

    verdict = None
    mine, rule = results.get("heldout-mine"), results.get("heldout-rule")
    if mine and rule:
        within = mine["rate"] is None or mine["rate"] <= BUDGET
        fewer = mine["claude"] < rule["claude"]
        verdict = "PASS" if within and fewer else "FAIL"
        print(
            f"\nADR 0007: wrong rate within {BUDGET:.0%}: {within}, "
            f"fewer calls to Claude than the rule: {fewer} -> {verdict}"
        )

    # No timestamp, so rerunning on unchanged runs leaves the file unchanged in git.
    SUMMARY.parent.mkdir(exist_ok=True)
    summary = {"frozen": FROZEN, "budget": BUDGET, "verdict": verdict, "policies": results}
    SUMMARY.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    tasks = {t.id: t for t in load_tasks(ROOT / "tasks")}
    export = {"instructions": {}, "runs": {}}
    for run in runs:
        name = score(run)["name"]
        data = export_steps(run, tasks)
        replayed = sum(o["passed"] for o in data["outcome"].values())
        if replayed != results[name]["passed_n"]:
            raise SystemExit(
                f"{run.name}: replay gives {replayed} passed, metrics.json says "
                f"{results[name]['passed_n']}"
            )
        export["runs"][name] = data
        for task_id in data["outcome"]:
            export["instructions"][task_id] = tasks[task_id].instruction
    STEPS.write_text(json.dumps(export, indent=1, sort_keys=True) + "\n")
    print(f"\nwrote {SUMMARY.relative_to(ROOT)} and {STEPS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
