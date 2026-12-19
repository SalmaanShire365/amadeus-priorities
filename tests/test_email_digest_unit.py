"""Unit tests for email digest (no model calls)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("SPIKE_BUSINESS", "Larkspur Home Care, a home care agency")
os.environ.setdefault("SPIKE_TODAY", "2026-12-14")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent / "samples" / "larkspur-home-care"
WATCHED = ROOT / "watched"

import engine  # noqa: E402


def _make_fake_chat(email_ok=True):
    """Return a stateful chat mock.

    For .eml, extract() calls chat() in this order:
      1. EMAIL_SCHEMA (email classification) — line 549
      2. ITEM_SCHEMA (read_part)               — line 587

    *email_ok* controls the first call.  Second call always returns a dummy item list.
    """
    state = {"_n": 0}

    def fake_chat(system, user, schema, cap=1200):
        n = state["_n"]
        state["_n"] += 1
        if n == 0:  # email classification
            if not email_ok:
                raise ValueError("email chat failed")
            return {
                "category": "needs_action",
                "summary": "Test",
                "ask": "Call back",
                "date_words": "Dec 15",
                "quote": "Please call me back",
            }
        # ITEM_SCHEMA — read_part always returns a dummy
        return {"items": [{"title": "test item", "evidence": ""}]}

    return fake_chat, state


def test_email_has_from_subject_due(monkeypatch):
    """Successful chat -> meta['email'] contains from, subject, and due."""
    fake_chat, _ = _make_fake_chat(email_ok=True)
    monkeypatch.setattr(engine, "chat", fake_chat)
    monkeypatch.setattr(engine, "WATCHED", WATCHED)

    path = ROOT / "watched" / "email" / "2026-12-09_04.eml"
    items, note, meta = engine.extract(path, "email/2026-12-09_04.eml")

    email = meta["email"]
    assert "from" in email
    assert "subject" in email
    assert "due" in email


def test_failing_chat_stores_error_keeps_items(monkeypatch):
    """Exception from chat -> meta['email']={'error': ...} and items still returned."""
    fake_chat, _ = _make_fake_chat(email_ok=False)
    monkeypatch.setattr(engine, "chat", fake_chat)
    monkeypatch.setattr(engine, "WATCHED", WATCHED)

    path = ROOT / "watched" / "email" / "2026-12-09_04.eml"
    items, note, meta = engine.extract(path, "email/2026-12-09_04.eml")

    assert isinstance(items, list) and len(items) > 0
    assert meta["email"]["error"].startswith("ValueError: email chat failed")


def test_missing_quote_returns_missing(monkeypatch):
    """Empty quote -> locate returns match 'missing'."""
    def fake_chat(system, user, schema, cap=1200):
        if "email_digest" in str(schema):
            return {
                "category": "fyi",
                "summary": "No action needed",
                "ask": None,
                "date_words": None,
                "quote": "",
            }
        return {"items": [{"title": "test item", "evidence": ""}]}

    monkeypatch.setattr(engine, "chat", fake_chat)
    monkeypatch.setattr(engine, "WATCHED", WATCHED)

    path = ROOT / "watched" / "email" / "2026-12-09_04.eml"
    items, note, meta = engine.extract(path, "email/2026-12-09_04.eml")

    quote = meta["email"]["quote"]
    loc = engine.locate("email/2026-12-09_04.eml", quote)
    assert loc["match"] == "missing"
