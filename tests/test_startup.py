"""Tests for startup checks: missing_packages() and model_problem()."""
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ENGINE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE_DIR))
import engine


# ---- missing_packages --------------------------------------------------------


def test_missing_packages_returns_empty_when_all_available():
    """All three packages are installed in the test environment."""
    assert engine.missing_packages() == []


def _find_spec_without(*missing):
    real = engine.importlib.util.find_spec

    def fake(name, *args, **kwargs):
        return None if name in missing else real(name, *args, **kwargs)
    return fake


def test_missing_packages_reports_python_docx_when_docx_not_found(monkeypatch):
    monkeypatch.setattr(engine.importlib.util, "find_spec", _find_spec_without("docx"))
    assert engine.missing_packages() == ["python-docx"]


def test_missing_packages_reports_pypdf_when_not_found(monkeypatch):
    monkeypatch.setattr(engine.importlib.util, "find_spec", _find_spec_without("pypdf"))
    assert engine.missing_packages() == ["pypdf"]


def test_missing_packages_reports_openpyxl_when_not_found(monkeypatch):
    monkeypatch.setattr(engine.importlib.util, "find_spec", _find_spec_without("openpyxl"))
    assert engine.missing_packages() == ["openpyxl"]


def test_missing_packages_returns_list_of_pip_name_strings(monkeypatch):
    monkeypatch.setattr(engine.importlib.util, "find_spec", _find_spec_without("openpyxl", "pypdf", "docx"))
    result = engine.missing_packages()
    assert isinstance(result, list)
    assert all(isinstance(p, str) for p in result)
    assert sorted(result) == ["openpyxl", "pypdf", "python-docx"]


def test_main_exits_1_and_prints_install_line_when_package_missing(tmp_path):
    """Running engine.py with a package hidden prints its pip name and the install command, then exits 1."""
    # Hide docx by patching find_spec, then run engine.py as __main__ in a fresh interpreter.
    runner = tmp_path / "run.py"
    runner.write_text(
        "import importlib.util, runpy, sys\n"
        "real = importlib.util.find_spec\n"
        "importlib.util.find_spec = lambda n, *a, **k: None if n == 'docx' else real(n, *a, **k)\n"
        f"sys.path.insert(0, {str(ENGINE_DIR)!r})\n"
        f"sys.argv = [{str(ENGINE_DIR / 'engine.py')!r}]\n"
        f"runpy.run_path({str(ENGINE_DIR / 'engine.py')!r}, run_name='__main__')\n"
    )
    env = {**os.environ, "AMADEUS_STATE": str(tmp_path / "state.json"), "AMADEUS_WATCHED": str(tmp_path / "w"),
           "AMADEUS_PORT": "1"}
    r = subprocess.run([sys.executable, str(runner)], capture_output=True, text=True, timeout=30, env=env)
    out = r.stdout + r.stderr
    assert r.returncode == 1, out
    assert "python-docx" in out
    assert "python3 -m pip install -r requirements.txt" in out
    assert "serving" not in out


# ---- model_problem -----------------------------------------------------------

OK_PATHS = {"/v1/models", "/api/tags"}  # openai backend, ollama backend


class _OKHandler(BaseHTTPRequestHandler):
    """Returns 200 for each backend's check path, 404 for everything else."""

    def do_GET(self):
        if self.path in OK_PATHS:
            body = b'{"data":[]}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass  # silence logs


class _BadHandler(BaseHTTPRequestHandler):
    """Returns 500 for each backend's check path."""

    def do_GET(self):
        self.send_response(500 if self.path in OK_PATHS else 404)
        self.end_headers()

    def log_message(self, *args):
        pass


def _serve(handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://{server.server_address[0]}:{server.server_address[1]}"


@pytest.fixture(scope="module")
def ok_server():
    server, url = _serve(_OKHandler)
    yield url
    server.shutdown()


@pytest.fixture(scope="module")
def bad_server():
    server, url = _serve(_BadHandler)
    yield url
    server.shutdown()


def _closed_port():
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        return sk.getsockname()[1]


def _point_at(monkeypatch, backend, base):
    """Point engine at `base` for the given backend; returns the exact URL model_problem() should try."""
    monkeypatch.setattr(engine, "BACKEND", backend)
    if backend == "openai":
        monkeypatch.setattr(engine, "LLM_URL", f"{base}/v1")
        return f"{base}/v1/models"
    monkeypatch.setattr(engine, "OLLAMA_URL", base)
    return f"{base}/api/tags"


@pytest.mark.parametrize("backend", ["openai", "ollama"])
def test_model_problem_returns_none_when_backend_ok(monkeypatch, ok_server, backend):
    _point_at(monkeypatch, backend, ok_server)
    assert engine.model_problem() is None


@pytest.mark.parametrize("backend", ["openai", "ollama"])
def test_model_problem_returns_line_with_url_when_port_closed(monkeypatch, backend):
    url = _point_at(monkeypatch, backend, f"http://127.0.0.1:{_closed_port()}")
    result = engine.model_problem(timeout=2)
    assert isinstance(result, str)
    assert "\n" not in result
    assert url in result
    assert "/v1/v1" not in result
    assert "refused" in result.lower()


@pytest.mark.parametrize("backend", ["openai", "ollama"])
def test_model_problem_returns_line_when_backend_returns_500(monkeypatch, bad_server, backend):
    url = _point_at(monkeypatch, backend, bad_server)
    result = engine.model_problem()
    assert isinstance(result, str)
    assert url in result
    assert "HTTP 500" in result


def test_model_problem_says_what_to_do(monkeypatch):
    _point_at(monkeypatch, "openai", f"http://127.0.0.1:{_closed_port()}")
    assert "AMADEUS_BACKEND=ollama" in engine.model_problem(timeout=2)
    _point_at(monkeypatch, "ollama", f"http://127.0.0.1:{_closed_port()}")
    assert "ollama serve" in engine.model_problem(timeout=2).lower()


def test_openai_url_with_trailing_slash_is_not_doubled(monkeypatch, ok_server):
    monkeypatch.setattr(engine, "BACKEND", "openai")
    monkeypatch.setattr(engine, "LLM_URL", f"{ok_server}/v1/")
    assert engine.model_problem() is None


def test_import_makes_no_model_call():
    """Importing engine must not contact the model server: PROBLEM stays None until __main__ starts the check."""
    r = subprocess.run([sys.executable, "-c", "import engine; print(engine.PROBLEM)"], cwd=ENGINE_DIR,
                       capture_output=True, text=True, timeout=30,
                       env={**os.environ, "AMADEUS_BACKEND": "openai", "AMADEUS_LLM_URL": "http://127.0.0.1:1/v1"})
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "None"
