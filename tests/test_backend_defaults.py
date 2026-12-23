"""Verify the default values for BACKEND, LLM_URL and OLLAMA_URL in engine.py."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable


def _fresh_import(env_overrides: dict | None = None) -> subprocess.CompletedProcess:
    """Run a minimal Python that imports engine and prints the three constants."""
    code = (
        "import os, sys; "
        "sys.path.insert(0, os.environ['CLEARVIEW_ROOT']); "
        "import engine; "
        "print(f'{engine.BACKEND}|{engine.LLM_URL}|{engine.OLLAMA_URL}')"
    )
    env = os.environ.copy()
    # Clear the three env vars so the defaults kick in
    env.pop("AMADEUS_BACKEND", None)
    env.pop("AMADEUS_LLM_URL", None)
    env.pop("OLLAMA_URL", None)
    env["CLEARVIEW_ROOT"] = str(ROOT)
    if env_overrides:
        env.update(env_overrides)
    return subprocess.run(
        [PYTHON, "-c", code],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env=env,
    )


def test_backend_defaults_to_ollama():
    r = _fresh_import()
    assert r.returncode == 0, f"import failed: {r.stderr}"
    backend, _, _ = r.stdout.strip().split("|")
    assert backend == "ollama", f"expected 'ollama', got '{backend}'"


def test_llm_url_defaults_to_local():
    r = _fresh_import()
    assert r.returncode == 0, f"import failed: {r.stderr}"
    _, url, _ = r.stdout.strip().split("|")
    assert url == "http://127.0.0.1:8080/v1", f"expected local default, got '{url}'"
    assert "100.94" not in url, "100.94.x private IP must not be a default"


def test_ollama_url_defaults_to_local():
    r = _fresh_import()
    assert r.returncode == 0, f"import failed: {r.stderr}"
    _, _, ollama_url = r.stdout.strip().split("|")
    assert ollama_url == "http://127.0.0.1:11434", f"expected local default, got '{ollama_url}'"


def test_backend_can_be_overridden():
    r = _fresh_import({"AMADEUS_BACKEND": "openai"})
    assert r.returncode == 0, f"import failed: {r.stderr}"
    backend, _, _ = r.stdout.strip().split("|")
    assert backend == "openai", f"expected 'openai', got '{backend}'"


def test_llm_url_can_be_overridden():
    r = _fresh_import({"AMADEUS_LLM_URL": "http://myserver:9000/v1"})
    assert r.returncode == 0, f"import failed: {r.stderr}"
    _, url, _ = r.stdout.strip().split("|")
    assert url == "http://myserver:9000/v1", f"expected override, got '{url}'"


def test_ollama_url_can_be_overridden():
    r = _fresh_import({"OLLAMA_URL": "http://localhost:11435"})
    assert r.returncode == 0, f"import failed: {r.stderr}"
    _, _, ollama_url = r.stdout.strip().split("|")
    assert ollama_url == "http://localhost:11435", f"expected override, got '{ollama_url}'"
