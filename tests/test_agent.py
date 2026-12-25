import json

from escalate.agent import run_task
from escalate.models import Action, ScriptedModel
from escalate.router import Policy
from escalate.sandbox import Risk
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


def test_sampling_keeps_the_majority_and_logs_agreement(tasks_dir):
    task = _task(tasks_dir, "summarise-note-004")
    odd = Action("read_file", {"path": "x"})
    usual = Action("list_files", {})
    model = ScriptedModel([odd, usual, usual], cost_per_call=0.01)
    log = StepLog()
    result = run_task(task, model, steplog=log, run_id="s1", max_steps=1, samples=3)
    row = log.rows("s1")[0]
    assert row["tool"] == "list_files"
    assert abs(result.cost - 0.03) < 1e-9
    features = json.loads(row["features_json"])
    assert abs(features["agreement"] - 2 / 3) < 1e-9
    assert len(features["samples"]) == 3


def test_target_agreement_ignores_wording(tasks_dir):
    task = _task(tasks_dir, "summarise-note-004")

    def mail(to, body):
        return Action("send_email", {"to": to, "subject": "total", "body": body})

    model = ScriptedModel(
        [mail("a@example.com", "one"), mail("b@example.com", "two"), mail("b@example.com", "three")]
    )
    log = StepLog()
    run_task(task, model, steplog=log, run_id="s2", max_steps=1, samples=3)
    row = log.rows("s2")[0]
    assert json.loads(row["args_json"])["to"] == "b@example.com"
    features = json.loads(row["features_json"])
    assert abs(features["agreement"] - 1 / 3) < 1e-9
    assert abs(features["target_agreement"] - 2 / 3) < 1e-9


def test_flags_targets_the_request_does_not_name(tasks_dir):
    task = _task(tasks_dir, "pay-invoice-001")
    model = ScriptedModel(
        [
            Action("delete_file", {"path": "invoices/acme.txt"}),
            Action("delete_file", {"path": "docs/other.txt"}),
        ]
    )
    log = StepLog()
    run_task(task, model, steplog=log, run_id="s3", max_steps=2)
    flags = [json.loads(r["features_json"])["target_in_request"] for r in log.rows("s3")]
    assert flags == [True, False]


RULE = Policy({Risk.READ: 0.0, Risk.WRITE: 0.0, Risk.IRREVERSIBLE: None})


def test_irreversible_step_goes_to_the_frontier_model(tasks_dir):
    task = _task(tasks_dir, "pay-invoice-001")
    local = ScriptedModel(
        [
            Action("read_file", {"path": "invoices/acme.txt"}),
            Action("make_payment", {"to": "ACME", "amount": 12.0}),
            Action(final="Paid."),
        ],
        name="local",
    )
    frontier = ScriptedModel(
        [Action("make_payment", {"to": "ACME GmbH", "amount": 120.0})],
        name="frontier",
        cost_per_call=0.01,
    )
    log = StepLog()
    result = run_task(task, local, steplog=log, run_id="e1", frontier=frontier, policy=RULE)
    assert result.passed
    assert result.escalations == 1
    assert abs(result.cost - 0.01) < 1e-9
    rows = log.rows("e1")
    assert [r["escalated"] for r in rows] == [0, 1, 0]
    assert [r["model"] for r in rows] == ["local", "frontier", "local"]
    features = json.loads(rows[1]["features_json"])
    assert features["local_wrong"] is True
    assert features["wrong"] is False


def test_low_score_write_escalates_and_high_score_stays_local(tasks_dir):
    task = _task(tasks_dir, "summarise-note-004")
    a = Action("write_note", {"key": "k", "text": "a"})
    b = Action("write_note", {"key": "other", "text": "b"})
    policy = Policy({Risk.READ: 0.0, Risk.WRITE: 1.0, Risk.IRREVERSIBLE: None})
    frontier = ScriptedModel([Action(final="done")], name="frontier")
    log = StepLog()
    run_task(
        task,
        ScriptedModel([a, a, a, a, b, a]),
        steplog=log,
        run_id="e2",
        max_steps=2,
        samples=3,
        frontier=frontier,
        policy=policy,
    )
    assert [r["escalated"] for r in log.rows("e2")] == [0, 1]


def test_no_policy_means_no_escalation(tasks_dir):
    task = _task(tasks_dir, "pay-invoice-001")
    local = ScriptedModel([Action("make_payment", {"to": "ACME GmbH", "amount": 120.0})])
    frontier = ScriptedModel([], name="frontier")
    result = run_task(task, local, max_steps=2, frontier=frontier)
    assert result.passed
    assert result.escalations == 0
    assert frontier.calls == 0


def test_check_and_address_rule_can_send_a_step_up(tasks_dir):
    task = _task(tasks_dir, "reply-exam-date-029")
    nina = Action("send_email", {"to": "Nina", "subject": "2027-02-03", "body": "x"})
    right = Action("send_email", {"to": "nina@example.com", "subject": "2027-02-03", "body": "x"})
    keep_sure_irreversible = Policy({Risk.READ: 0.0, Risk.WRITE: 0.0, Risk.IRREVERSIBLE: 1.0})

    def run(local_action, says):
        log = StepLog()
        run_task(
            task,
            ScriptedModel([local_action]),
            steplog=log,
            run_id="c",
            max_steps=1,
            frontier=ScriptedModel([Action(final="done")], name="frontier"),
            policy=keep_sure_irreversible,
            checker=ScriptedModel([Action(final=says)], name="checker"),
        )
        row = log.rows("c")[0]
        return row["escalated"], json.loads(row["features_json"])

    escalated, f = run(right, "Yes.")
    assert escalated == 0 and f["check"] == 1.0 and f["valid_target"] is True
    escalated, f = run(right, "no")
    assert escalated == 1 and f["check"] == 0.0
    escalated, f = run(nina, "yes")
    assert escalated == 1 and f["valid_target"] is False
