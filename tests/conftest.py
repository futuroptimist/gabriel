import os
import stat
import subprocess  # nosec B404
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def assert_repo_script_executable() -> Callable[[Path], None]:
    """Check committed executable mode on every platform and real POSIX mode."""

    def check(script: Path) -> None:
        relative = script.relative_to(REPO_ROOT).as_posix()
        assert script.is_file(), f"{relative} must exist"
        result = subprocess.run(
            ["git", "ls-files", "--stage", "--", relative],
            check=True,
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )  # nosec B603 B607
        metadata, tracked_path = result.stdout.rstrip("\n").split("\t", 1)
        mode, _, stage = metadata.split()
        assert tracked_path == relative and stage == "0"
        assert mode == "100755", f"{relative} must have executable mode in Git"
        if os.name != "nt":
            assert script.stat().st_mode & stat.S_IXUSR, f"{relative} must be executable"

    return check
