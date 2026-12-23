"""Done and Dismiss must really save when engine.py runs as a script, the way an owner starts it. No model."""
import hashlib
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

HERE = pathlib.Path(__file__).resolve().parent.parent
NOTE = b"Reply to the state by Friday\n"
ITEM = {"id": "abc", "title": "Reply to the state", "status": "open", "priority": "high", "why": "Due soon.",
        "kind": "deadline", "owner": None, "due": "2026-12-18", "days": 4,
        "sources": [{"file": "note.txt", "evidence": "Reply to the state by Friday", "due": "2026-12-18"}]}


def ask(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data), timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def app(tmp_path):
    """The real script on a free port, with one item already read. Yields (base url, state file)."""
    watched, state = tmp_path / "watched", tmp_path / "state.json"
    watched.mkdir()
    (watched / "note.txt").write_bytes(NOTE)
    state.write_text(json.dumps({"files": {"note.txt": {"hash": hashlib.sha256(NOTE).hexdigest(), "items": [], "note": None}},
                                 "items": [ITEM]}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "AMADEUS_WATCHED": str(watched), "AMADEUS_STATE": str(state), "AMADEUS_PORT": str(port),
           "SPIKE_TODAY": "2026-12-14"}
    proc = subprocess.Popen([sys.executable, str(HERE / "engine.py")], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            try:
                if ask(base + "/api/state")[1]["status"] == "watching":
                    break
            except OSError:
                pass
            time.sleep(0.1)
        else:
            pytest.fail("the engine did not start")
        yield base, state
    finally:
        proc.terminate()
        proc.wait(10)


def test_done_is_saved_in_memory_and_on_disk(app):
    base, state = app
    assert ask(base + "/api/handled", {"id": "abc", "action": "done", "note": "Sent it"})[0] == 200
    want = {"action": "done", "note": "Sent it", "at": "2026-12-14"}
    assert ask(base + "/api/state")[1]["actions"]["abc"] == want
    on_disk = json.loads(state.read_text())
    assert on_disk["actions"]["abc"] == want
    assert len(on_disk["items"]) == 1  # saving an action must not lose anything else


def test_dismiss_needs_a_note_and_keeps_it(app):
    base, _ = app
    assert ask(base + "/api/handled", {"id": "abc", "action": "dismiss"})[0] == 400
    assert ask(base + "/api/handled", {"id": "abc", "action": "dismiss", "note": "Not ours"})[0] == 200
    assert ask(base + "/api/state")[1]["actions"]["abc"]["note"] == "Not ours"


def test_never_says_saved_when_it_was_not(app):
    base, _ = app
    assert ask(base + "/api/handled", {"id": "nope", "action": "done"}) == (400, {"error": "item not found"})
    assert ask(base + "/api/handled", {"id": "abc", "action": "banana"})[0] == 400
    assert ask(base + "/api/state")[1]["actions"] == {}
