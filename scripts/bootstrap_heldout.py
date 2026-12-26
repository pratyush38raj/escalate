"""Bootstrap confidence intervals for the held-out runs.

Resamples the 40 held-out tasks with replacement and recomputes each policy's numbers, so
every figure in the results table gets a 95% range. The same resampled tasks are used for
every policy, which makes the differences between policies paired.

Pass or fail per task isn't stored in the logs, so each task is replayed in the sandbox
with exactly the actions that ran. The replay reproduces the pass counts of the real runs.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np

from escalate.agent import FREE_TEXT, run_task
from escalate.models import Action, ScriptedModel
from escalate.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "bootstrap.json"
RISKY = ("write", "irreversible")
DRAWS = 5000
SEED = 0


def decision(tool: str, args: dict) -> str:
    kept = {k: v for k, v in args.items() if k not in FREE_TEXT.get(tool, set())}
    if "amount" in kept:
        kept["amount"] = float(kept["amount"])
    return tool + json.dumps(kept, sort_keys=True)


def per_task(run: Path, tasks: dict) -> dict[str, dict]:
    """Pass, cost, calls to Claude and local risky decisions for each task in one run."""
    local_model = json.loads((run / "config.json").read_text())["model"]
    con = sqlite3.connect(f"file:{run / 'steps.sqlite'}?immutable=1", uri=True)
    query = (
        "SELECT task_id, model, escalated, tool, args_json, risk, output, cost, features_json "
        "FROM steps ORDER BY id"
    )
    rows = con.execute(query).fetchall()
    con.close()

    out: dict[str, dict] = {}
    actions: dict[str, list[Action]] = {}
    for task, model, escalated, tool, args, risk, output, cost, features in rows:
        t = out.setdefault(task, {"cost": 0.0, "claude": 0, "local": {}})
        args = json.loads(args or "{}")
        actions.setdefault(task, []).append(
            Action(tool, args) if tool else Action(final=output or "")
        )
        on_frontier = bool(escalated) or model != local_model or "anthropic/" in local_model
        t["cost"] += cost or 0.0
        t["claude"] += on_frontier
        if risk in RISKY and not on_frontier:
            key = decision(tool, args)
            wrong = bool(json.loads(features or "{}").get("wrong"))
            t["local"][key] = t["local"].get(key, False) or wrong
    for task, acts in actions.items():
        result = run_task(tasks[task], ScriptedModel(acts), max_steps=len(acts) + 1)
        out[task]["passed"] = bool(result.passed)
    return out


def ci(values: np.ndarray) -> list[float]:
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return [float(low), float(high)]


def main() -> None:
    tasks = {t.id: t for t in load_tasks(ROOT / "tasks")}
    runs = {}
    for run in sorted(ROOT.glob("runs/*_heldout-*")):
        if (run / "steps.sqlite").exists():
            name = json.loads((run / "meta.json").read_text())["name"]
            runs[name] = per_task(run, tasks)
    if not runs:
        print("no held-out runs yet")
        return

    ids = sorted(set.intersection(*(set(r) for r in runs.values())))
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, len(ids), size=(DRAWS, len(ids)))

    columns = {}
    for name, r in runs.items():
        passed = np.array([r[t]["passed"] for t in ids], dtype=float)
        cost = np.array([r[t]["cost"] for t in ids])
        claude = np.array([r[t]["claude"] for t in ids], dtype=float)
        n_local = np.array([len(r[t]["local"]) for t in ids], dtype=float)
        wrong = np.array([sum(r[t]["local"].values()) for t in ids], dtype=float)
        sums = {
            k: v[draws].sum(axis=1)
            for k, v in {
                "passed": passed,
                "cost": cost,
                "claude": claude,
                "n_local": n_local,
                "wrong": wrong,
            }.items()
        }
        with np.errstate(invalid="ignore", divide="ignore"):
            rate = np.where(sums["n_local"] > 0, sums["wrong"] / sums["n_local"], np.nan)
        columns[name] = sums | {"rate": rate}

    summary: dict[str, dict] = {"draws": DRAWS, "seed": SEED, "tasks": len(ids), "policies": {}}
    print(f"95% bootstrap ranges over {len(ids)} tasks, {DRAWS} draws\n")
    print(
        f"{'run':<18} {'tasks passed':>14} {'cost ($)':>14} {'calls to Claude':>16} "
        f"{'local wrong rate':>17}"
    )
    for name, c in columns.items():
        row = {
            "passed": ci(c["passed"]),
            "cost": ci(c["cost"]),
            "claude": ci(c["claude"]),
            "wrong_rate": ci(c["rate"]) if not np.all(np.isnan(c["rate"])) else None,
        }
        summary["policies"][name] = row
        rate = (
            "-"
            if row["wrong_rate"] is None
            else (f"{row['wrong_rate'][0]:.1%}-{row['wrong_rate'][1]:.1%}")
        )
        print(
            f"{name:<18} {row['passed'][0]:>6.0f}-{row['passed'][1]:<7.0f}"
            f"{row['cost'][0]:>7.2f}-{row['cost'][1]:<6.2f} "
            f"{row['claude'][0]:>8.0f}-{row['claude'][1]:<7.0f} {rate:>17}"
        )

    pairs = {}
    if "heldout-mine" in columns and "heldout-rule" in columns:
        m, r = columns["heldout-mine"], columns["heldout-rule"]
        pairs["calls saved vs rule"] = ci(r["claude"] - m["claude"])
        pairs["tasks lost vs rule"] = ci(r["passed"] - m["passed"])
    if "heldout-mine" in columns and "heldout-frontier" in columns:
        m, f = columns["heldout-mine"], columns["heldout-frontier"]
        pairs["cost as share of Claude only"] = ci(m["cost"] / f["cost"])
    summary["paired"] = pairs
    if pairs:
        print("\npaired, same resampled tasks for both:")
        for k, (lo, hi) in pairs.items():
            shown = f"{lo:.0%} to {hi:.0%}" if "share" in k else f"{lo:.0f} to {hi:.0f}"
            print(f"  {k}: {shown}")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(f"\nwrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
