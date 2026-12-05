import shutil
import subprocess
from pathlib import Path

import pytest


def test_spellcheck_docs() -> None:
    if shutil.which("aspell") is None:
        pytest.skip("aspell binary is required for spellcheck tests")
    root = Path(__file__).resolve().parents[1]
    # The spellchecker may use a newer interpreter than the app test suite.
    spellchecker = shutil.which("pyspelling")
    assert spellchecker is not None, "install the pyspelling tool when aspell is available"
    subprocess.run([spellchecker, "-c", ".spellcheck.yaml"], cwd=root, check=True)


def test_spellcheck_wordlist_is_text() -> None:
    """Keep the custom spellcheck wordlist reviewable as plain UTF-8 text."""

    wordlist = Path("dict/allow.txt").read_bytes()

    assert b"\0" not in wordlist  # nosec B101
    wordlist.decode("utf-8")
