"""Runs the tests of the dashboard cards (cards.test.mjs) in Node."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
def test_cards() -> None:
    result = subprocess.run(
        [str(NODE), "--test", str(Path(__file__).with_name("cards.test.mjs"))], capture_output=True, text=True, timeout=60, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
