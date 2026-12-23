from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_sphinx_builds_successfully(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    build_dir = tmp_path / "sphinx"

    result = subprocess.run(
        [
            os.environ.get("GABRIEL_SPHINX_PYTHON", sys.executable),
            "scripts/build_sphinx_docs.py",
            "--output",
            str(build_dir),
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, f"Sphinx build failed: {result.stdout}\n{result.stderr}"

    index_html = build_dir / "index.html"
    assert index_html.exists(), "Sphinx build did not produce index.html"

    html = index_html.read_text(encoding="utf-8")
    assert "Gabriel API Reference" in html


def test_missing_sphinx_points_to_docs_requirements() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-S", "scripts/build_sphinx_docs.py", "--help"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Python 3.13+" in result.stderr
    assert "requirements-sphinx.txt" in result.stderr
    assert "requirements.txt" not in result.stderr
