"""call_llm(): send chat messages to a free local model (Gemma 3 via Ollama).

- Model: environment variable IDSR_MODEL, default "gemma3:4b".
- Server: the ollama package reads OLLAMA_HOST (default http://localhost:11434),
  so a Docker container can point at Ollama on the host computer.
- format="json" asks Ollama for a JSON reply; temperature 0 and a fixed seed
  make the output as repeatable as the model allows.
- Any failure (Ollama not installed, not running, model not pulled) is raised as
  RuntimeError with advice. draft_checked() in src/guard.py catches it and falls
  back to the stub drafter, so the pipeline never stops because of the LLM.

No API key or paid service is used.
Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import os

DEFAULT_MODEL = "gemma3:4b"
OPTIONS = {"temperature": 0, "seed": 0}


def model_name() -> str:
    return os.environ.get("IDSR_MODEL", DEFAULT_MODEL)


def call_llm(messages: list[dict]) -> str:
    """Return the model's reply text (expected to be JSON) for the given messages."""
    try:
        import ollama
        response = ollama.chat(model=model_name(), messages=messages,
                               format="json", options=OPTIONS)
        return response.message.content
    except Exception as err:  # any failure becomes one clear error
        raise RuntimeError(
            f"LLM call failed ({type(err).__name__}: {err}). "
            f"Check that Ollama is installed and running (`ollama serve`) and that the model "
            f"is pulled (`ollama pull {model_name()}`), or run without --llm to use the stub."
        ) from err


def llm_available() -> bool:
    """True if Ollama answers and the model is pulled (used by the app and live tests)."""
    try:
        import ollama
        names = {m.model for m in ollama.list().models}
        wanted = model_name()
        return wanted in names or f"{wanted}:latest" in names
    except Exception:
        return False
