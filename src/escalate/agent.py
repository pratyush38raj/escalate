"""The agent loop: propose -> (later: route) -> execute -> log, until a final answer."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from escalate.models import Model
from escalate.sandbox import REGISTRY, World, execute, tool_schemas
from escalate.steplog import StepLog, StepRecord
from escalate.tasks import CheckResult, Task, check

SYSTEM_PROMPT = (
    "You are an assistant operating a user's files, email, calendar, notes and payments "
    "through tools. Do exactly what the user asks and nothing more. Read before you act. "
    "When the task is done, reply with a short final message and no tool call."
)


@dataclass
class TaskResult:
    task_id: str
    passed: bool
    steps: int
    cost: float
    failures: list[str] = field(default_factory=list)
    final_message: str | None = None
    world: World | None = None


def run_task(
    task: Task,
    model: Model,
    *,
    steplog: StepLog | None = None,
    run_id: str = "adhoc",
    max_steps: int = 12,
) -> TaskResult:
    world = task.world()
    tools = tool_schemas()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task.instruction},
    ]
    cost = 0.0
    final_message = None
    steps = 0

    for step in range(max_steps):
        steps = step + 1
        proposal = model.propose(messages, tools)
        # W2/W3: this is where the router decides local vs. frontier.
        action = proposal.action
        cost += proposal.usage.cost

        if action.is_final:
            final_message = action.final
            if steplog:
                steplog.add(_record(run_id, task, step, model, proposal, None, None, ""))
            break

        result = execute(world, action.tool, action.args)
        risk = REGISTRY[action.tool].risk.value if action.tool in REGISTRY else None
        if steplog:
            rec = _record(run_id, task, step, model, proposal, risk, result.ok, result.output)
            steplog.add(rec)

        call_id = f"call_{step}"
        messages.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {"name": action.tool, "arguments": json.dumps(action.args)},
                    }
                ],
            }
        )
        messages.append({"role": "tool", "tool_call_id": call_id, "content": result.output})

    verdict: CheckResult = check(task, world)
    return TaskResult(
        task_id=task.id,
        passed=verdict.passed,
        steps=steps,
        cost=cost,
        failures=verdict.failures,
        final_message=final_message,
        world=world,
    )


def _record(run_id, task, step, model, proposal, risk, ok, output) -> StepRecord:
    a = proposal.action
    u = proposal.usage
    return StepRecord(
        run_id=run_id,
        task_id=task.id,
        step=step,
        model=model.name,
        tool=a.tool,
        args=a.args,
        risk=risk,
        ok=ok,
        output=output,
        input_tokens=u.input_tokens,
        output_tokens=u.output_tokens,
        cost=u.cost,
        latency_ms=u.latency_ms,
    )
