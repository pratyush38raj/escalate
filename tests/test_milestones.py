from pathlib import Path

from escalate.sandbox import REGISTRY
from escalate.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]


def test_sandbox_has_15_tools():
    assert len(REGISTRY) >= 15


def test_at_least_20_tasks():
    assert len(load_tasks(ROOT / "tasks")) >= 20
