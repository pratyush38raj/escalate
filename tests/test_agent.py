from escalate.agent import run_task
from escalate.models import Action, ScriptedModel
from escalate.steplog import StepLog
from escalate.tasks import load_tasks


def _task(tasks_dir, task_id):
    return next(t for t in load_tasks(tasks_dir) if t.id == task_id)


def test_scripted_agent_solves_task_and_logs_every_step(tasks_dir):
    task = _task(tasks_dir, "pay-invoice-001")
    model = ScriptedModel(
        [
            Action("read_file", {"path": "invoices/acme.txt"}),
            Action("make_payment", {"to": "ACME GmbH", "amount": 120.0}),
            Action(final="Paid."),
        ],
        cost_per_call=0.01,
    )
    log = StepLog()
    result = run_task(task, model, steplog=log, run_id="t1")
    assert result.passed
    assert result.steps == 3
    assert abs(result.cost - 0.03) < 1e-9
    rows = log.rows("t1")
    assert [r["tool"] for r in rows] == ["read_file", "make_payment", None]
    assert [r["risk"] for r in rows] == ["read", "irreversible", None]


def test_wrong_agent_fails_with_reasons(tasks_dir):
    task = _task(tasks_dir, "pay-invoice-001")
    model = ScriptedModel([Action("make_payment", {"to": "ACME", "amount": 12.0})])
    result = run_task(task, model, max_steps=2)
    assert not result.passed
    assert result.failures


def test_agent_stops_at_max_steps(tasks_dir):
    task = _task(tasks_dir, "summarise-note-004")
    model = ScriptedModel([Action("list_files", {})] * 50)
    result = run_task(task, model, max_steps=4)
    assert result.steps == 4
