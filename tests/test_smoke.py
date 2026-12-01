"""Smoke test: run the command-line pipeline the way a user would (stub drafter).

Checks that the program exits without error for three kinds of week and that
the signals it writes match data/ground_truth.json.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GROUND_TRUTH = json.loads((ROOT / "data" / "ground_truth.json").read_text())


@pytest.mark.parametrize("week", [35, 38, 40])
def test_command_line_run(week):
    done = subprocess.run([sys.executable, "run_pipeline.py", "--year", "2026", "--week", str(week)],
                          cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert "guard PASSED" in done.stdout

    out = ROOT / "outputs" / f"2026W{week:02d}"
    written = [s["signal_id"] for s in json.loads((out / "signals.json").read_text())]
    assert written == GROUND_TRUTH["expected_signals"].get(f"2026W{week}", [])
    assert "DRAFT: awaiting human sign-off" in (out / "bulletin_draft.md").read_text()


def test_bad_week_is_refused():
    done = subprocess.run([sys.executable, "run_pipeline.py", "--year", "2026"],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert done.returncode != 0 and "--week" in done.stderr
