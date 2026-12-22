"""Another website open in the same browser must not be able to read or change anything."""
import http.client
import pathlib
import sys
import threading
from http.server import ThreadingHTTPServer

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import engine


@pytest.fixture
def port():
    server = ThreadingHTTPServer(("127.0.0.1", 0), engine.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


def ask(port, method, path, headers, body=None):
    c = http.client.HTTPConnection("127.0.0.1", port)
    c.request(method, path, body, headers)
    return c.getresponse().status


def test_own_page_works(port):
    assert ask(port, "GET", "/", {}) == 200
    here = {"Host": f"localhost:{port}", "Origin": f"http://localhost:{port}"}
    assert ask(port, "POST", "/api/action", here, b"{}") == 400  # reached the handler


def test_other_sites_are_refused(port):
    assert ask(port, "GET", "/api/state", {"Host": "evil.example"}) == 403
    assert ask(port, "POST", "/api/folders", {"Origin": "http://evil.example"}, b"{}") == 403
