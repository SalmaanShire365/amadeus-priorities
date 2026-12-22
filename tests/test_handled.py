"""Tests for handled module: key, item_keys, item_id, view, mark."""
import copy
import json
import os
import re
import socket
import sys
import threading
import unittest
import urllib.parse
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine
import handled


class HandledTests(unittest.TestCase):
    """Unit tests for handled.py functions."""

    def setUp(self):
        self._orig_state = engine.state.copy()
        engine.state = {
            "items": [
                {"id": 0, "title": "Fix van brakes", "sources": [
                    {"file": "added/maintenance_log.csv", "evidence": "Van 2 brakes need replacing by 18 Dec"}]},
                {"id": 1, "title": "Call Hansen", "sources": [
                    {"file": "added/quotes.txt", "evidence": "Request quote from Hansen Heating"}]},
            ],
            "actions": {},
        }

    def tearDown(self):
        engine.state = self._orig_state

    def test_key_is_stable(self):
        item = {
            "id": 0, "title": "Fix van brakes", "sources": [
                {"file": "added/maintenance_log.csv", "evidence": "Van 2 brakes need replacing by 18 Dec"}]}
        k1 = handled.key(item)
        k2 = handled.key(item)
        self.assertEqual(k1, k2)
        self.assertEqual(len(k1), 12)

    def test_key_differs_for_different_items(self):
        items = [
            {"id": 0, "title": "Fix van brakes", "sources": [
                {"file": "added/maintenance_log.csv", "evidence": "Van 2 brakes need replacing by 18 Dec"}]},
            {"id": 1, "title": "Call Hansen", "sources": [
                {"file": "added/quotes.txt", "evidence": "Request quote from Hansen Heating"}]},
        ]
        k0 = handled.key(items[0])
        k1 = handled.key(items[1])
        self.assertNotEqual(k0, k1)

    def test_item_keys_returns_ids(self):
        keys = handled.item_keys()
        self.assertEqual(set(keys), {"0", "1"})

    def test_item_id_finds_item(self):
        item = handled.item_id("0")
        self.assertIsNotNone(item)
        self.assertEqual(item["title"], "Fix van brakes")

    def test_item_id_returns_none_when_missing(self):
        item = handled.item_id("999")
        self.assertIsNone(item)

    def test_mark_done(self):
        handled.mark("0", "done")
        actions = engine.state.get("actions") or {}
        self.assertIn("0", actions)
        self.assertEqual(actions["0"]["action"], "done")
        self.assertEqual(actions["0"]["at"], engine.TODAY.isoformat())

    def test_mark_dismiss_requires_note(self):
        handled.mark("0", "dismiss")
        actions = engine.state.get("actions") or {}
        self.assertNotIn("0", actions)

    def test_mark_invalid_action(self):
        handled.mark("0", "banana")
        actions = engine.state.get("actions") or {}
        self.assertNotIn("0", actions)

    def test_mark_missing_item(self):
        handled.mark("999", "done")
        actions = engine.state.get("actions") or {}
        self.assertNotIn("999", actions)

    def test_mark_persists_to_state_file(self):
        orig_save = engine.save_state
        saved = {}

        def mock_save():
            saved["called"] = True

        try:
            engine.save_state = mock_save
            handled.mark("0", "done")
            self.assertTrue(saved.get("called"))
        finally:
            engine.save_state = orig_save

    def test_view(self):
        engine.state["actions"] = {"0": {"action": "done", "note": "Ordered", "at": "2026-12-22"}}
        result = handled.view()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["action"]["action"], "done")
        self.assertEqual(result[0]["item"]["title"], "Fix van brakes")

    def test_view_excludes_non_handled(self):
        engine.state["actions"] = {"0": {"action": "done", "note": "Ordered", "at": "2026-12-22"}}
        result = handled.view()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["item"]["id"], 0)


class HandledEngineTests(unittest.TestCase):
    """Engine integration: /api/handled POST and /api/state actions."""

    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        handler_class = _make_handled_handler()
        cls.server = HTTPServer(("127.0.0.1", cls.port), handler_class)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self._orig_items = engine.state.get("items", [])
        self._orig_actions = engine.state.get("actions", {})
        engine.state["items"] = [
            {"id": 0, "title": "Fix van brakes", "sources": [
                {"file": "added/maintenance_log.csv", "evidence": "Van 2 brakes"}]},
            {"id": 1, "title": "Call Hansen", "sources": [
                {"file": "added/quotes.txt", "evidence": "Quote Hansen"}]},
        ]
        engine.state["actions"] = {}

    def tearDown(self):
        engine.state["items"] = self._orig_items
        engine.state["actions"] = self._orig_actions

    def test_post_handled_done(self):
        data = json.dumps({"id": "0", "action": "done", "note": "Ordered"}).encode()
        req = urllib.request.Request(f"{self.base}/api/handled", data=data,
                                     headers={"Content-Type": "application/json"})
        resp = urllib.request.urlopen(req)
        body = json.loads(resp.read())
        self.assertEqual(resp.status, 200)
        self.assertEqual(body["action"], "done")

    def test_post_handled_dismiss_requires_note(self):
        data = json.dumps({"id": "0", "action": "dismiss"}).encode()
        req = urllib.request.Request(f"{self.base}/api/handled", data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            resp = urllib.request.urlopen(req)
            body = json.loads(resp.read())
            self.fail("Expected HTTPError 400")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

    def test_api_state_includes_actions(self):
        req = urllib.request.Request(f"{self.base}/api/state")
        resp = urllib.request.urlopen(req)
        body = json.loads(resp.read())
        self.assertIn("actions", body)


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _make_handled_handler():
    """Create a Handler class wired for handled actions."""
    class Handler(engine.Handler):
        def do_POST(self):
            url = urllib.parse.urlsplit(self.path)
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if url.path == "/api/handled":
                try:
                    req = json.loads(data)
                except (json.JSONDecodeError, ValueError):
                    return self.reply(400, {"error": "not JSON"})
                status, body = engine.apply_handled_action(req)
                return self.reply(status, body)
            return self.reply(404, {"error": "not found"})

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            if url.path == "/api/state":
                with engine.lock:
                    body = json.dumps({**engine.state, "items": engine.state.get("items") or [],
                                       "actions": engine.state.get("actions") or {},
                                       "stories": {}, "findings": [], "today": "2026-12-22"}).encode()
                return self.reply(200, body)
            self.reply(404, b"")

    return Handler


if __name__ == "__main__":
    unittest.main()
