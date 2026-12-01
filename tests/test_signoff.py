"""Tests for the human sign-off step (CONTRACTS.md section 11) and the Streamlit app."""
import json
from datetime import datetime

import pytest

from run_pipeline import run
from src.signoff import record_signoff

NOW = datetime(2026, 10, 6, 10, 15)


@pytest.fixture
def out_dir(tmp_path):
    return run(2026, 40, out_root=tmp_path)["out_dir"]


def test_approve_writes_final_bulletin(out_dir):
    rec = record_signoff(out_dir, "District Surveillance Focal Person", True, now=NOW)
    final = (out_dir / "bulletin_final.md").read_text()
    assert "APPROVED by District Surveillance Focal Person on 2026-10-06T10:15:00" in final
    assert "DRAFT" not in final
    saved = json.loads((out_dir / "signoff.json").read_text())
    assert saved == {"epi_year": 2026, "epi_week": 40, "approved": True,
                     "reviewer": "District Surveillance Focal Person",
                     "timestamp": "2026-10-06T10:15:00", "comment": "", "guard_passed": True}
    assert rec.approved


def test_reject_needs_comment(out_dir):
    with pytest.raises(AssertionError, match="comment"):
        record_signoff(out_dir, "Reviewer", False, "")


def test_reject_writes_no_final(out_dir):
    record_signoff(out_dir, "Reviewer", True, now=NOW)
    record_signoff(out_dir, "Reviewer", False, "Mention the Kuluba late report.", now=NOW)
    assert not (out_dir / "bulletin_final.md").exists()
    assert json.loads((out_dir / "signoff.json").read_text())["approved"] is False


def test_reviewer_required(out_dir):
    with pytest.raises(AssertionError, match="reviewer"):
        record_signoff(out_dir, "  ", True)


def test_failed_guard_needs_comment_to_approve(out_dir):
    g = json.loads((out_dir / "guard_result.json").read_text())
    g["passed"] = False
    (out_dir / "guard_result.json").write_text(json.dumps(g))
    with pytest.raises(ValueError, match="failed the guard"):
        record_signoff(out_dir, "Reviewer", True)
    record_signoff(out_dir, "Reviewer", True, "Checked the numbers by hand.")


def test_app_runs_and_shows_draft():
    st_testing = pytest.importorskip("streamlit.testing.v1")
    app = st_testing.AppTest.from_file("../src/app_signoff.py", default_timeout=60).run()
    assert not app.exception
    app.sidebar.button[0].click().run()
    assert not app.exception
    text = " ".join(m.value for m in app.markdown)
    assert "Weekly IDSR Epidemiological Bulletin: Epi Week 40, 2026" in text
    assert app.metric[0].value == "2"
