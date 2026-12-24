"""Week-1 goals as tests. Remove each marker once it passes (strict xfail turns red)."""

from pathlib import Path

import pytest

from escalate.sandbox import REGISTRY
from escalate.tasks import load_tasks

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.xfail(strict=True, reason="W1: add 2 more tools (target ~15)")
def test_sandbox_has_15_tools():
    assert len(REGISTRY) >= 15


@pytest.mark.xfail(strict=True, reason="W1: write tasks up to 20 (target 40-60 by W2)")
def test_at_least_20_tasks():
    assert len(load_tasks(ROOT / "tasks")) >= 20
