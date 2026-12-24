import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    """An empty git repo with one commit, for run-logging tests."""

    def git(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "test")
    (tmp_path / "README.md").write_text("x\n")
    (tmp_path / ".gitignore").write_text("runs/\n")
    git("add", ".")
    git("commit", "-qm", "init")
    return tmp_path


@pytest.fixture
def tasks_dir() -> Path:
    return ROOT / "tasks"
