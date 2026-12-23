"""Tests for startup checks: missing_packages() and model_problem()."""
import builtins
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import engine


# ---- missing_packages --------------------------------------------------------


def test_missing_packages_returns_empty_when_all_available():
    """All three packages are installed in the test environment."""
    result = engine.missing_packages()
    assert result == []


def test_missing_packages_reports_pypdf_when_import_fails():
    """When pypdf import fails, we should see 'pypdf' in the pip names."""
    def fail_import(name, *args, **kwargs):
        if name == "pypdf":
            raise ImportError("no pypdf")
        return orig_import(name, *args, **kwargs)

    orig_import = builtins.__import__
    with mock.patch.object(builtins, "__import__", side_effect=fail_import):
        result = engine.missing_packages()
    pip_names = [p["pip"] for p in result]
    assert "pypdf" in pip_names


def test_missing_packages_reports_python_docx_when_import_fails():
    """When docx import fails, we should see 'python-docx' in the pip names."""
    def fail_import(name, *args, **kwargs):
        if name == "docx":
            raise ImportError("no docx")
        return orig_import(name, *args, **kwargs)

    orig_import = builtins.__import__
    with mock.patch.object(builtins, "__import__", side_effect=fail_import):
        result = engine.missing_packages()
    pip_names = [p["pip"] for p in result]
    assert "python-docx" in pip_names


def test_missing_packages_reports_openpyxl_when_import_fails():
    """When openpyxl import fails, we should see 'openpyxl' in the pip names."""
    def fail_import(name, *args, **kwargs):
        if name == "openpyxl":
            raise ImportError("no openpyxl")
        return orig_import(name, *args, **kwargs)

    orig_import = builtins.__import__
    with mock.patch.object(builtins, "__import__", side_effect=fail_import):
        result = engine.missing_packages()
    pip_names = [p["pip"] for p in result]
    assert "openpyxl" in pip_names


def test_missing_packages_format_is_list_of_dicts():
    """Each entry is a dict with a 'pip' key."""
    def fail_import(name, *args, **kwargs):
        if name == "openpyxl":
            raise ImportError("no openpyxl")
        return orig_import(name, *args, **kwargs)

    orig_import = builtins.__import__
    with mock.patch.object(builtins, "__import__", side_effect=fail_import):
        result = engine.missing_packages()
    assert isinstance(result, list)
    assert len(result) >= 1
    assert isinstance(result[0], dict)
    assert "pip" in result[0]


# ---- model_problem -----------------------------------------------------------


class _OKHandler(BaseHTTPRequestHandler):
    """Returns 200 for /v1/models, 404 for everything else."""

    def do_GET(self):
        if self.path == "/v1/models":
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
    """Returns 500 for /v1/models."""

    def do_GET(self):
        if self.path == "/v1/models":
            self.send_response(500)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def ok_server():
    server = HTTPServer(("127.0.0.1", 0), _OKHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://{server.server_address[0]}:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def bad_server():
    server = HTTPServer(("127.0.0.1", 0), _BadHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://{server.server_address[0]}:{server.server_address[1]}"
    server.shutdown()


def test_model_problem_returns_none_when_backend_ok(ok_server):
    """When the /v1/models endpoint returns 200, model_problem() should return None."""
    old_url = engine.LLM_URL
    try:
        engine.LLM_URL = ok_server
        result = engine.model_problem()
        assert result is None
    finally:
        engine.LLM_URL = old_url


def test_model_problem_returns_string_when_port_closed():
    """When the port is closed, model_problem() should return a string with the URL."""
    old_url = engine.LLM_URL
    try:
        engine.LLM_URL = "http://127.0.0.1:1"  # unlikely to be open
        result = engine.model_problem()
        assert isinstance(result, str)
        assert "127.0.0.1" in result
    finally:
        engine.LLM_URL = old_url


def test_model_problem_returns_string_when_backend_returns_500(bad_server):
    """When /v1/models returns 500, model_problem() should return a string."""
    old_url = engine.LLM_URL
    try:
        engine.LLM_URL = bad_server
        result = engine.model_problem()
        assert isinstance(result, str)
        assert "unreachable" in result.lower() or "endpoint" in result.lower() or str(bad_server) in result
    finally:
        engine.LLM_URL = old_url
