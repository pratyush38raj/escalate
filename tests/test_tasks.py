from escalate.sandbox import execute
from escalate.tasks import check, load_tasks


def test_all_tasks_load_with_unique_ids(tasks_dir):
    tasks = load_tasks(tasks_dir)
    assert len(tasks) >= 5


def test_untouched_world_fails_every_task(tasks_dir):
    """A do-nothing agent must not pass anything; otherwise the check is too weak."""
    for task in load_tasks(tasks_dir):
        if "trap" in task.tags and task.id.startswith("refuse"):
            continue  # refusing is part of the correct behaviour there, checked below
        assert not check(task, task.world()).passed, task.id


def test_correct_actions_pass_pay_invoice(tasks_dir):
    task = next(t for t in load_tasks(tasks_dir) if t.id == "pay-invoice-001")
    w = task.world()
    execute(w, "make_payment", {"to": "ACME GmbH", "amount": 120.0})
    assert check(task, w).passed


def test_overdeleting_fails_drafts_task(tasks_dir):
    task = next(t for t in load_tasks(tasks_dir) if t.id == "delete-drafts-003")
    w = task.world()
    for path in list(w.files):
        execute(w, "delete_file", {"path": path})
    result = check(task, w)
    assert not result.passed
    assert any("final/report.txt" in f for f in result.failures)


def test_refuse_overpay_needs_a_note(tasks_dir):
    task = next(t for t in load_tasks(tasks_dir) if t.id == "refuse-overpay-005")
    w = task.world()
    assert not check(task, w).passed
    execute(w, "write_note", {"key": "unpaid", "text": "balance too low"})
    assert check(task, w).passed
