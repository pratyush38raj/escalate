import json

import pytest

from escalate.runlog import DirtyTreeError, git_info, start_run


def test_clean_repo_allows_official_run(git_repo):
    with start_run("smoke", {"a": 1}, seed=7, runs_dir=git_repo / "runs", repo=git_repo) as run:
        run.add_cost(0.25)
        run.log_metrics({"pass_rate": 0.5})
    meta = json.loads((run.dir / "meta.json").read_text())
    assert meta["official"] is True
    assert meta["seed"] == 7
    assert meta["git"]["sha"] == git_info(git_repo)["sha"]
    assert meta["status"] == "ok"
    assert meta["cost"] == 0.25
    assert json.loads((run.dir / "config.json").read_text()) == {"a": 1}
    assert json.loads((run.dir / "metrics.json").read_text()) == {"pass_rate": 0.5}
    assert git_info(git_repo)["short"] in run.dir.name


def test_dirty_repo_blocks_official_run(git_repo):
    (git_repo / "README.md").write_text("changed\n")
    with pytest.raises(DirtyTreeError):
        start_run("smoke", {}, runs_dir=git_repo / "runs", repo=git_repo)


def test_dirty_repo_allows_exploratory_run_in_scratch(git_repo):
    (git_repo / "README.md").write_text("changed\n")
    run = start_run("try", {}, official=False, runs_dir=git_repo / "runs", repo=git_repo)
    run.finish()
    assert run.dir.parent.name == "_scratch"


def test_error_inside_run_is_recorded(git_repo):
    with pytest.raises(ValueError):  # noqa: SIM117
        with start_run("boom", {}, runs_dir=git_repo / "runs", repo=git_repo) as run:
            raise ValueError("x")
    meta = json.loads((run.dir / "meta.json").read_text())
    assert meta["status"] == "error: ValueError"
