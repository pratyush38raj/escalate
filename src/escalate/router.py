from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from scipy.stats import beta

from escalate.models import Action
from escalate.sandbox import Risk


def agreement(samples: list[Action]) -> float:
    """Fraction of samples that equal the most common proposal (by Action.key()).

    agreement([a, a, b]) == 2/3; agreement([]) raises ValueError.
    """
    if not samples:
        raise ValueError("need at least one sample")
    counts = Counter(s.key() for s in samples)
    return max(counts.values()) / len(samples)


def clopper_pearson_upper(errors: int, n: int, alpha: float = 0.05) -> float:
    """One-sided (1 - alpha) upper confidence bound on an error rate.

    Computed as scipy.stats.beta.ppf(1 - alpha, errors + 1, n - errors), or 1.0 if errors == n.
    """
    if n <= 0 or errors >= n:
        return 1.0
    return float(beta.ppf(1 - alpha, errors + 1, n - errors))


def choose_threshold(
    scores: list[float], wrong: list[bool], budget: float, alpha: float = 0.05
) -> float | None:
    """Lowest threshold t such that, over calibration steps with score >= t, the
    Clopper-Pearson upper bound on the wrong-action rate is <= budget.

    Lower t means more steps stay local (cheaper). Return None if no t works
    (then that risk class must always escalate).
    """
    for t in sorted(set(scores)):
        kept = [w for s, w in zip(scores, wrong, strict=True) if s >= t]
        if clopper_pearson_upper(sum(kept), len(kept), alpha) <= budget:
            return t
    return None


@dataclass
class Policy:
    """Per-risk-class thresholds learned by choose_threshold. None = always escalate."""

    thresholds: dict[Risk, float | None]

    def decide(self, risk: Risk, score: float) -> str:
        """Return "local" or "escalate"."""
        t = self.thresholds.get(risk)
        return "local" if t is not None and score >= t else "escalate"
