import importlib.util
from pathlib import Path

from escalate.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]


def _maker():
    spec = importlib.util.spec_from_file_location("maker", ROOT / "scripts" / "make_heldout2.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_heldout2_matches_the_generator():
    written = {t.id: t for t in load_tasks(ROOT / "heldout2")}
    built = _maker().build()
    assert sorted(written) == sorted(t.id for t, _ in built)
    for t, _ in built:
        w = written[t.id]
        assert (w.instruction, w.initial, w.expect, w.correct) == (
            t.instruction,
            t.initial,
            t.expect,
            t.correct,
        ), t.id


def test_every_heldout2_task_passes_its_own_checks():
    maker = _maker()
    for t, wrong in maker.build():
        assert maker.problems(t, wrong) == [], t.id
