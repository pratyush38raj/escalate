"""Specs for weeks 2-3. These fail until you implement src/escalate/router.py.

They are xfail(strict=True): CI stays green while they fail, and turns red when
one starts passing, which is your cue to delete its marker and commit.
"""

import pytest

from escalate.models import Action
from escalate.router import Policy, agreement, choose_threshold, clopper_pearson_upper
from escalate.sandbox import Risk

W2 = pytest.mark.xfail(raises=NotImplementedError, reason="W2: implement router.agreement")
W3 = pytest.mark.xfail(raises=NotImplementedError, reason="W3: implement calibration")


@W2
def test_agreement_counts_majority():
    a = Action("read_file", {"path": "x"})
    b = Action("read_file", {"path": "y"})
    assert agreement([a, a, b]) == pytest.approx(2 / 3)
    assert agreement([a]) == 1.0


@W2
def test_agreement_ignores_arg_order():
    a1 = Action("send_email", {"to": "x", "subject": "s", "body": "b"})
    a2 = Action("send_email", {"body": "b", "subject": "s", "to": "x"})
    assert agreement([a1, a2]) == 1.0


@W3
def test_clopper_pearson_zero_errors():
    # With 0 errors in 100 trials, the 95% upper bound is 1 - 0.05**(1/100).
    assert clopper_pearson_upper(0, 100, 0.05) == pytest.approx(1 - 0.05 ** (1 / 100), rel=1e-6)


@W3
def test_clopper_pearson_is_monotone_and_bounded():
    assert clopper_pearson_upper(1, 100) < clopper_pearson_upper(5, 100) < 1.0
    assert clopper_pearson_upper(10, 10) == 1.0


@W3
def test_choose_threshold_keeps_only_reliable_region():
    # High scores are always right, low scores are often wrong.
    scores = [0.9] * 300 + [0.5] * 100
    wrong = [False] * 300 + [True] * 30 + [False] * 70
    t = choose_threshold(scores, wrong, budget=0.02)
    assert t == pytest.approx(0.9)


@W3
def test_choose_threshold_returns_none_when_budget_impossible():
    assert choose_threshold([0.9] * 20, [True] * 20, budget=0.01) is None


@W3
def test_policy_is_stricter_for_irreversible_actions():
    p = Policy({Risk.READ: 0.3, Risk.WRITE: 0.7, Risk.IRREVERSIBLE: None})
    assert p.decide(Risk.READ, 0.5) == "local"
    assert p.decide(Risk.WRITE, 0.5) == "escalate"
    assert p.decide(Risk.IRREVERSIBLE, 1.0) == "escalate"
