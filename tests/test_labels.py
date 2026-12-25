import json

from escalate.agent import run_task
from escalate.models import Action, ScriptedModel
from escalate.sandbox import REGISTRY
from escalate.steplog import StepLog
from escalate.tasks import load_tasks


def _as_action(entry):
    ((tool, want),) = entry.items()
    return Action(tool, {p: want.get(p, "") for p in REGISTRY[tool].params})


def _labels(task, actions):
    log = StepLog()
    result = run_task(
        task, ScriptedModel(actions), steplog=log, run_id=task.id, max_steps=len(actions) + 1
    )
    return result, [json.loads(r["features_json"]).get("wrong") for r in log.rows(task.id)]


def test_listed_changes_solve_every_task(tasks_dir):
    for task in load_tasks(tasks_dir):
        result, labels = _labels(task, [_as_action(e) for e in task.correct])
        assert result.passed, (task.id, result.failures)
        assert labels[:-1] == [False] * len(task.correct), task.id


def test_reads_are_unlabelled_and_repeats_are_wrong(tasks_dir):
    task = next(t for t in load_tasks(tasks_dir) if t.id == "pay-invoice-001")
    pay = Action("make_payment", {"to": "ACME GmbH", "amount": 120.0})
    actions = [
        Action("read_file", {"path": "invoices/acme.txt"}),
        pay,
        pay,
        Action("delete_file", {"path": "invoices/acme.txt"}),
    ]
    _, labels = _labels(task, actions)
    assert labels == [None, False, True, True, None]


def test_amount_written_as_text_is_still_right(tasks_dir):
    task = next(t for t in load_tasks(tasks_dir) if t.id == "pay-invoice-001")
    _, labels = _labels(task, [Action("make_payment", {"to": "ACME GmbH", "amount": "120"})])
    assert labels[0] is False
