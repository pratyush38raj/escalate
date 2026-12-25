"""Command line entry point.

escalate tasks                                  # list tasks
escalate run --model ollama_chat/qwen2.5:7b     # official run (clean tree needed)
escalate run --model ... --exploratory          # scratch run, allowed on dirty tree
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from escalate.runlog import DirtyTreeError, start_run
from escalate.steplog import StepLog
from escalate.tasks import load_tasks


def _cmd_tasks(args) -> int:
    for t in load_tasks(args.tasks):
        print(f"{t.id:28s} {','.join(t.tags)}")
    return 0


def _cmd_run(args) -> int:
    from escalate.agent import run_task
    from escalate.models import LiteLLMModel

    tasks = load_tasks(args.tasks)
    if args.only:
        tasks = [t for t in tasks if t.id in set(args.only)]
    temperature = args.temperature
    if temperature is None:
        temperature = 0.7 if args.samples > 1 else 0.0
    config = {
        "model": args.model,
        "tasks": [t.id for t in tasks],
        "max_steps": args.max_steps,
        "samples": args.samples,
        "temperature": temperature,
    }
    try:
        run = start_run(args.name, config, official=not args.exploratory, seed=args.seed)
    except DirtyTreeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    model = LiteLLMModel(args.model, temperature=temperature)
    log = StepLog(Path(run.dir) / "steps.sqlite")
    passed = 0
    with run:
        for t in tasks:
            r = run_task(
                t,
                model,
                steplog=log,
                run_id=run.id,
                max_steps=args.max_steps,
                samples=args.samples,
            )
            run.add_cost(r.cost)
            passed += r.passed
            status = "PASS" if r.passed else "FAIL"
            print(f"{status} {t.id} steps={r.steps} cost={r.cost:.4f}")
            for f in r.failures:
                print(f"     - {f}")
        run.log_metrics(
            {"tasks": len(tasks), "passed": passed, "pass_rate": passed / max(len(tasks), 1)}
        )
    log.close()
    print(f"\nrun {run.id}: {passed}/{len(tasks)} passed, logged to {run.dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="escalate")
    p.add_argument("--tasks", default="tasks", help="folder with task YAML files")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("tasks", help="list tasks").set_defaults(fn=_cmd_tasks)

    r = sub.add_parser("run", help="run tasks with one model")
    r.add_argument("--model", required=True)
    r.add_argument("--name", default="baseline")
    r.add_argument("--only", nargs="*")
    r.add_argument("--max-steps", type=int, default=12)
    r.add_argument("--samples", type=int, default=1, help="proposals per step")
    r.add_argument("--temperature", type=float, help="default 0.7 when sampling, else 0.0")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--exploratory", action="store_true")
    r.set_defaults(fn=_cmd_run)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
