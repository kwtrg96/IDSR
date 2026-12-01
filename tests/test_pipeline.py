"""End-to-end test of run_pipeline.run() with the stub drafter (no LLM)."""
import json

from run_pipeline import run

EXPECTED_FILES = {"rejected_rows.csv", "dq_report.json", "signals.json", "bulletin_facts.json",
                  "narrative.json", "guard_result.json", "bulletin_draft.md"}


def test_week40_end_to_end(tmp_path):
    result = run(2026, 40, out_root=tmp_path)
    out = result["out_dir"]
    assert out.name == "2026W40"
    assert {f.name for f in out.iterdir()} == EXPECTED_FILES
    assert [s["signal_id"] for s in result["signals"]] == [
        "cholera-Kasese-2026W40", "trypanosomiasis-Koboko-2026W40"]
    assert result["guard"]["passed"] and result["guard"]["mode_used"] == "stub"
    assert result["rejected_rows"] == 1  # P3, read from the whole file

    bulletin = (out / "bulletin_draft.md").read_text()
    assert "# Weekly IDSR Epidemiological Bulletin: Epi Week 40, 2026" in bulletin
    assert "| Cholera | 3 | 0 | 0.0 | Kasese | – |" in bulletin
    assert "| Kasese | 67 | 67 |" in bulletin
    assert "DRAFT: awaiting human sign-off" in bulletin
    assert "SYNTHETIC DATA" in bulletin
    assert json.loads((out / "bulletin_facts.json").read_text())["dq_caveats"] == ["Kasese"]


def test_quiet_week(tmp_path):
    result = run(2026, 38, out_root=tmp_path)
    assert result["signals"] == [] and result["guard"]["passed"]
    assert "Signal details" not in (result["out_dir"] / "bulletin_draft.md").read_text()


def test_llm_mode_with_fake_model(tmp_path):
    from src.drafter import draft
    from tests.test_drafter import facts_and_signals
    good = json.dumps(draft(*facts_and_signals(40)))
    result = run(2026, 40, mode="llm", out_root=tmp_path, call=lambda m: good)
    assert result["guard"]["mode_used"] == "llm"
