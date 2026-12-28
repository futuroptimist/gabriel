"""Tests for the developer bootstrap script."""

from __future__ import annotations

import os
import subprocess  # nosec B404
import sys
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_setup_script_exists_and_is_executable(
    assert_repo_script_executable: Callable[[Path], None],
) -> None:
    script = REPO_ROOT / "scripts" / "setup.sh"
    assert_repo_script_executable(script)
    assert b"\r\n" not in script.read_bytes(), "Bash script must have LF line endings"


def _bash_executable() -> str:
    if os.name != "nt":
        return "bash"
    # Git for Windows ships a native Git Bash; avoid the system WSL launcher.
    result = subprocess.run(
        ["git", "--exec-path"],
        check=True,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )  # nosec B603 B607
    # <Git>/mingw64/libexec/git-core is the standard Git-for-Windows layout.
    git_root = Path(result.stdout.strip()).resolve().parents[2]
    bash = git_root / "bin" / "bash.exe"
    assert bash.is_file(), f"Git Bash not found: {bash}"
    return str(bash)


def test_setup_script_supports_dry_run(tmp_path: Path) -> None:
    # A cold fixture ensures the dry-run previews venv creation even when the
    # contributor already has an environment in the repository.
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "setup.sh").write_bytes(
        (REPO_ROOT / "scripts" / "setup.sh").read_bytes()
    )
    bash = _bash_executable()
    python = Path(sys.executable).as_posix()
    if os.name == "nt":
        converted = subprocess.run(
            [bash, "-c", 'cygpath -u "$1"', "bash", python],
            check=True,
            capture_output=True,
            text=True,
            cwd=tmp_path,
        )  # nosec B603 B607
        python = converted.stdout.strip()
    result = subprocess.run(
        [bash, "scripts/setup.sh", "--dry-run", "--python", python],
        check=False,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={**os.environ, "CI": "1"},
    )  # nosec B603 B607
    assert result.returncode == 0, result.stdout + result.stderr
    stdout = result.stdout
    assert "-m venv" in stdout  # nosec B101
    assert "pre-commit install" in stdout  # nosec B101
