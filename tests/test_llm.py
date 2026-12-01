"""Tests for src/llm.py. The real model is only used by the test marked `live`."""
import json
from types import SimpleNamespace

import pytest

from src import llm
from src.schemas import NARRATIVE_KEYS


def fake_response(text):
    return SimpleNamespace(message=SimpleNamespace(content=text))


def test_call_llm_sends_contract_settings(monkeypatch):
    import ollama
    seen = {}

    def fake_chat(**kwargs):
        seen.update(kwargs)
        return fake_response('{"ok": true}')

    monkeypatch.setattr(ollama, "chat", fake_chat)
    monkeypatch.delenv("IDSR_MODEL", raising=False)
    msgs = [{"role": "user", "content": "hi"}]
    assert llm.call_llm(msgs) == '{"ok": true}'
    assert seen["model"] == "gemma3:4b"
    assert seen["format"] == "json"
    assert seen["options"] == {"temperature": 0, "seed": 0}
    assert seen["messages"] == msgs


def test_model_can_be_changed(monkeypatch):
    import ollama
    seen = {}
    monkeypatch.setattr(ollama, "chat", lambda **k: seen.update(k) or fake_response("{}"))
    monkeypatch.setenv("IDSR_MODEL", "gemma3:1b")
    llm.call_llm([])
    assert seen["model"] == "gemma3:1b"


def test_failure_becomes_runtime_error_with_advice(monkeypatch):
    import ollama

    def broken(**kwargs):
        raise ConnectionError("connection refused")

    monkeypatch.setattr(ollama, "chat", broken)
    with pytest.raises(RuntimeError, match="ollama pull"):
        llm.call_llm([])


def test_pipeline_falls_back_to_stub_when_llm_down(monkeypatch, tmp_path):
    import ollama
    from run_pipeline import run

    def broken(**kwargs):
        raise ConnectionError("connection refused")

    monkeypatch.setattr(ollama, "chat", broken)
    result = run(2026, 40, mode="llm", out_root=tmp_path)  # uses the real call_llm
    assert result["guard"]["mode_used"].startswith("stub")
    assert result["guard"]["passed"]
    assert "LLM call failed" in result["guard"]["llm_problems"][0]


def test_llm_available_false_when_down(monkeypatch):
    import ollama

    def broken():
        raise ConnectionError("down")

    monkeypatch.setattr(ollama, "list", broken)
    assert llm.llm_available() is False


@pytest.mark.live
def test_live_gemma_drafts_a_passing_bulletin():
    """Needs Ollama running with the model pulled. Run with: python -m pytest -m live"""
    if not llm.llm_available():
        pytest.skip("Ollama or the model is not available on this computer")
    from src.guard import draft_checked
    from tests.test_drafter import facts_and_signals
    facts, sigs = facts_and_signals(40)
    out = draft_checked(facts, sigs, mode="llm")
    assert sorted(out["narrative"]) == sorted(NARRATIVE_KEYS)
    assert out["guard"].passed, out["llm_problems"]
    print(json.dumps({"mode_used": out["mode_used"], "attempts": out["attempts"]}))
