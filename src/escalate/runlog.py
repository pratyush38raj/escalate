"""Run logging: every experiment maps to an exact commit, config and seed.

Usage
-----
    with start_run("calibration", config={"model": "qwen"}, seed=0) as run:
        ...
        run.add_cost(0.12)
        run.log_metrics({"accuracy": 0.81})

Official runs (the default) refuse to start when the git working tree has
uncommitted changes, so every reported number can be traced to one commit.
Exploratory runs (``official=False``) are allowed on a dirty tree but are
written to ``runs/_scratch/``, which is git-ignored and never reported.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

TRACKED_PACKAGES = ("escalate-agent", "litellm", "scipy", "pyyaml")


class DirtyTreeError(RuntimeError):
    """Raised when an official run is started with uncommitted changes."""


def _git(args: list[str], cwd: Path) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return out.stdout.strip()


def git_info(repo: Path | str = ".") -> dict[str, Any]:
    """Return commit sha, branch and whether the working tree is dirty."""
    repo = Path(repo)
    try:
        sha = _git(["rev-parse", "HEAD"], repo)
        branch = _git(["rev-parse", "--abbrev-ref", "HEAD"], repo)
        dirty = bool(_git(["status", "--porcelain"], repo))
    except (subprocess.CalledProcessError, FileNotFoundError):
        return {"sha": None, "short": "nogit", "branch": None, "dirty": True}
    return {"sha": sha, "short": sha[:8], "branch": branch, "dirty": dirty}


def _package_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in TRACKED_PACKAGES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=str) + "\n")


@dataclass
class Run:
    """A single logged experiment. Create it with :func:`start_run`."""

    name: str
    dir: Path
    config: dict[str, Any]
    meta: dict[str, Any]
    metrics: dict[str, Any] = field(default_factory=dict)
    cost: float = 0.0
    _t0: float = field(default_factory=time.perf_counter)

    @property
    def id(self) -> str:
        return self.dir.name

    def log_metrics(self, metrics: dict[str, Any]) -> None:
        self.metrics.update(metrics)
        _write_json(self.dir / "metrics.json", self.metrics)

    def add_cost(self, amount: float) -> None:
        self.cost += amount

    def finish(self, status: str = "ok") -> None:
        self.meta.update(
            {
                "status": status,
                "finished_at": datetime.now(UTC).isoformat(),
                "duration_s": round(time.perf_counter() - self._t0, 3),
                "cost": round(self.cost, 6),
            }
        )
        _write_json(self.dir / "meta.json", self.meta)
        _write_json(self.dir / "metrics.json", self.metrics)

    def __enter__(self) -> Run:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.finish("ok" if exc_type is None else f"error: {exc_type.__name__}")


def start_run(
    name: str,
    config: dict[str, Any],
    *,
    official: bool = True,
    seed: int | None = None,
    runs_dir: Path | str = "runs",
    repo: Path | str = ".",
) -> Run:
    """Create ``runs/<timestamp>_<sha>_<name>/`` and record config + provenance."""
    git = git_info(repo)
    if official and git["dirty"]:
        raise DirtyTreeError(
            "Official runs need a clean working tree. Commit your changes first, "
            "or pass official=False for an exploratory run."
        )
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    base = Path(runs_dir) if official else Path(runs_dir) / "_scratch"
    run_dir = base / f"{stamp}_{git['short']}_{name}"
    run_dir.mkdir(parents=True, exist_ok=False)
    meta = {
        "name": name,
        "official": official,
        "seed": seed,
        "git": git,
        "started_at": datetime.now(UTC).isoformat(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": _package_versions(),
        "status": "running",
    }
    _write_json(run_dir / "config.json", config)
    _write_json(run_dir / "meta.json", meta)
    return Run(name=name, dir=run_dir, config=config, meta=meta)
