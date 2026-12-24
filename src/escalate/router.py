"""Routing: decide per step whether the local model's proposal can be trusted.

These are the core ideas of the project. They are deliberately left for you to
implement in weeks 2-3. tests/test_router_spec.py describes the expected
behaviour; those tests are marked xfail(strict=True), so when your
implementation passes them pytest will tell you to remove the marker.
"""

from __future__ import annotations

from dataclasses import dataclass

from escalate.models import Action
from escalate.sandbox import Risk


def agreement(samples: list[Action]) -> float:
    """Fraction of samples that equal the most common proposal (by Action.key()).

    agreement([a, a, b]) == 2/3; agreement([]) raises ValueError.
    """
    raise NotImplementedError("W2")


def clopper_pearson_upper(errors: int, n: int, alpha: float = 0.05) -> float:
    """One-sided (1 - alpha) upper confidence bound on an error rate.

    Hint: scipy.stats.beta.ppf(1 - alpha, errors + 1, n - errors); return 1.0 if errors == n.
    """
    raise NotImplementedError("W3")


def choose_threshold(
    scores: list[float], wrong: list[bool], budget: float, alpha: float = 0.05
) -> float | None:
    """Lowest threshold t such that, over calibration steps with score >= t, the
    Clopper-Pearson upper bound on the wrong-action rate is <= budget.

    Lower t means more steps stay local (cheaper). Return None if no t works
    (then that risk class must always escalate).
    """
    raise NotImplementedError("W3")


@dataclass
class Policy:
    """Per-risk-class thresholds learned by choose_threshold. None = always escalate."""

    thresholds: dict[Risk, float | None]

    def decide(self, risk: Risk, score: float) -> str:
        """Return "local" or "escalate"."""
        raise NotImplementedError("W3")
