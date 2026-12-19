"""Owner actions on stories: confirm, resolve, dismiss, reopen."""
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine
from stories import act, settle, sync

SAMPLE = ROOT / "samples/larkspur-home-care"


@pytest.fixture
def office(monkeypatch, tmp_path):
    shutil.copytree(SAMPLE / "watched", tmp_path, dirs_exist_ok=True)
    monkeypatch.setattr(engine, "WATCHED", tmp_path)
    monkeypatch.setattr(engine, "TODAY", date(2026, 12, 14))
    monkeypatch.setattr(engine, "STATE", tmp_path / "state.json")
    monkeypatch.setitem(engine.state, "stories", {})
    monkeypatch.setitem(engine.state, "files", {})
    return tmp_path


def scan():
    engine.run_audits()
    return engine.state["stories"]


def story(stories, prefix):
    found = [s for sid, s in stories.items() if sid.startswith(prefix)]
    assert len(found) == 1, (prefix, list(stories))
    return found[0]


# ---- act() unit tests (no engine dependency) -------------------------------------------

def _make_story(facts=None, state="Needs Attention", owner=None):
    """Build a minimal story dict. Facts need 'note' and non-empty 'files' for settle/conflicts."""
    base = {
        "fact_id": "f1", "status": "open", "kind": "test", "note": "",
        "measures": [], "rows": [], "files": ["dummy"], "origin": "check",
        "label": "test fact", "severity": "high",
    }
    return {
        "id": "test-1",
        "state": state,
        "kind": "test",
        "finding": {"type": "test", "detail": "A test finding", "severity": "high"},
        "facts": facts or [base],
        "events": [],
        "owner": owner,
        "updated": None,
        "resolved_on": None,
        "created": "2026-12-14",
    }


def test_act_resolve_requires_note():
    s = _make_story()
    err = act(s, "resolve", "", date(2026, 12, 14))
    assert err == "resolve requires a note"


def test_act_dismiss_requires_note():
    s = _make_story()
    err = act(s, "dismiss", "   ", date(2026, 12, 14))
    assert err == "dismiss requires a note"


def test_act_unknown_action():
    s = _make_story()
    err = act(s, "banana", "x", date(2026, 12, 14))
    assert err == "Unknown action: banana"


def test_act_confirm_sets_owner():
    s = _make_story()
    err = act(s, "confirm", "Looks fine", date(2026, 12, 14))
    assert err is None
    assert s["owner"]["action"] == "confirm"
    assert s["owner"]["note"] == "Looks fine"
    assert s["owner"]["at"] == "2026-12-14"
    assert s["owner"]["facts"] == ["f1"]
    confirmed = [e for e in s["events"] if "You confirmed this" in e["what"]]
    assert len(confirmed) == 1
    assert confirmed[0]["why"] == "Looks fine"


def test_act_resolve_sets_owner_and_state():
    s = _make_story()
    err = act(s, "resolve", "CPR renewed", date(2026, 12, 14))
    assert err is None
    assert s["owner"]["action"] == "resolve"
    assert s["state"] == "Resolved"


def test_act_dismiss_sets_owner_and_state():
    s = _make_story()
    err = act(s, "dismiss", "Not our problem", date(2026, 12, 14))
    assert err is None
    assert s["owner"]["action"] == "dismiss"
    assert s["state"] == "Archived"


def test_act_reopen_clears_owner():
    s = _make_story(owner={"action": "resolve", "note": "x"})
    err = act(s, "reopen", None, date(2026, 12, 14))
    assert err is None
    assert s["owner"] is None
    assert s["state"] != "Archived"


# ---- settle() with owner actions --------------------------------------------------------

def test_settle_passes_owner_action_to_story_state(monkeypatch):
    from story_rules import story_state as _orig
    import stories

    captured = {}

    def _spy(facts, conflicts, today, owner=None, resolved_on=None):
        captured["owner"] = owner
        return _orig(facts, conflicts, today, owner=owner, resolved_on=resolved_on)

    monkeypatch.setattr(stories, "story_state", _spy)

    s = _make_story()
    settle(s, date(2026, 12, 14))
    assert captured.get("owner") is None

    act(s, "resolve", "Fixed it", date(2026, 12, 14))
    s["updated"] = "2026-12-14"
    settle(s, date(2026, 12, 15))
    assert captured.get("owner") == "resolve"


# ---- sync(): new fact after resolve/dismiss --------------------------------------------

def test_sync_new_fact_after_resolve_clears_owner(monkeypatch):
    """When a new fact joins a resolved/dismissed story, owner is cleared and event added."""
    from story_rules import story_state as _orig
    import stories

    captured = {}

    def _spy(facts, conflicts, today, owner=None, resolved_on=None):
        captured["owner"] = owner
        return _orig(facts, conflicts, today, owner=owner, resolved_on=resolved_on)

    monkeypatch.setattr(stories, "story_state", _spy)

    today = date(2026, 12, 14)

    # Mock check_fact: deterministic fact_id based on finding keys (or detail as fallback)
    def _mock_check_fact(finding, exports):
        keys = finding.get("keys", {})
        fact_id = keys.get("credential", finding["detail"][:20])
        return {
            "fact_id": fact_id,
            "kind": "test", "note": "", "detail": finding["detail"],
            "measures": [], "rows": [], "files": ["dummy"], "origin": "check",
            "label": "sync test", "severity": "high", "anchors": [],
            "due": today, "topics": [], "topics_from": "own", "dates": [],
        }

    monkeypatch.setattr(stories, "check_fact", _mock_check_fact)

    # CHECK_NAMES doesn't know "test" as a check type
    monkeypatch.setattr(stories, "CHECK_NAMES", {
        **stories.CHECK_NAMES, "test": "the test check",
    })

    # check_fixed on empty rows returns "fixed" → sync tries rows[0]["export"] and crashes.
    def _mock_check_fixed(fact, rows, today):
        return {"status": "unknown", "why": "no rows", "rows": []}
    monkeypatch.setattr(stories, "check_fixed", _mock_check_fixed)

    # match_score would return attach=False for empty-anchor mock facts, causing _place
    # to create a new story. Force attach=True so all findings go to the existing story.
    monkeypatch.setattr(stories, "match_score", lambda fact, sf: {"score": 100, "attach": True, "reasons": []})

    stories = {}
    findings = [{"type": "test", "title": "Test finding", "detail": "first issue",
                 "severity": "high", "money_at_risk": 0}]
    sources = {}
    rows = {}

    # First scan: create a story
    sync(stories, findings, sources, rows, today)
    sid = list(stories.keys())[0]
    assert stories[sid]["state"] == "Needs Attention"

    # Owner resolves
    act(stories[sid], "resolve", "Fixed", today)
    assert stories[sid]["owner"]["action"] == "resolve"
    assert stories[sid]["state"] == "Resolved"

    # Second scan: same finding re-appears → same fact_id → existing fact updated (no new event)
    sync(stories, findings, sources, rows, today)
    # The fact already exists, so owner should NOT be cleared by sync
    # (only new facts trigger the clear)
    assert stories[sid]["owner"]["action"] == "resolve"

    # Third scan: different finding → different fact_id → NEW fact added → owner cleared
    findings2 = [{"type": "test", "title": "Test finding 2", "detail": "first issue",
                  "keys": {"credential": "C06"}, "severity": "high", "money_at_risk": 0}]
    sync(stories, findings2, sources, rows, today)
    assert stories[sid]["owner"] is None
    new_events = [e for e in stories[sid]["events"]
                  if "New record" in e["what"]]
    assert len(new_events) == 1


def test_sync_new_fact_after_dismiss_clears_owner(monkeypatch):
    from story_rules import story_state as _orig
    import stories

    captured = {}

    def _spy(facts, conflicts, today, owner=None, resolved_on=None):
        captured["owner"] = owner
        return _orig(facts, conflicts, today, owner=owner, resolved_on=resolved_on)

    monkeypatch.setattr(stories, "story_state", _spy)

    today = date(2026, 12, 14)

    # Mock check_fact: deterministic fact_id based on finding keys (or detail as fallback)
    def _mock_check_fact(finding, exports):
        keys = finding.get("keys", {})
        fact_id = keys.get("credential", finding["detail"][:20])
        return {
            "fact_id": fact_id,
            "kind": "test", "note": "", "detail": finding["detail"],
            "measures": [], "rows": [], "files": ["dummy"], "origin": "check",
            "label": "dismiss test", "severity": "high", "anchors": [],
            "due": today, "topics": [], "topics_from": "own", "dates": [],
        }

    monkeypatch.setattr(stories, "check_fact", _mock_check_fact)

    # CHECK_NAMES doesn't know "test" as a check type
    monkeypatch.setattr(stories, "CHECK_NAMES", {
        **stories.CHECK_NAMES, "test": "the test check",
    })

    # check_fixed on empty rows returns "fixed" → sync tries rows[0]["export"] and crashes.
    def _mock_check_fixed(fact, rows, today):
        return {"status": "unknown", "why": "no rows", "rows": []}
    monkeypatch.setattr(stories, "check_fixed", _mock_check_fixed)

    # match_score would return attach=False for empty-anchor mock facts, causing _place
    # to create a new story. Force attach=True so all findings go to the existing story.
    monkeypatch.setattr(stories, "match_score", lambda fact, sf: {"score": 100, "attach": True, "reasons": []})

    stories = {}
    findings = [{"type": "test", "title": "Test finding", "detail": "first issue",
                 "severity": "high", "money_at_risk": 0}]
    sources = {}
    rows = {}

    sync(stories, findings, sources, rows, today)
    sid = list(stories.keys())[0]
    act(stories[sid], "dismiss", "Not relevant", today)
    assert stories[sid]["state"] == "Archived"

    # Same fact re-appears → owner NOT cleared (existing fact, not new)
    sync(stories, findings, sources, rows, today)
    assert stories[sid]["owner"]["action"] == "dismiss"

    # Different fact → owner cleared
    findings2 = [{"type": "test", "title": "Test finding 2", "detail": "first issue",
                  "keys": {"credential": "C06"}, "severity": "high", "money_at_risk": 0}]
    sync(stories, findings2, sources, rows, today)
    assert stories[sid]["owner"] is None


def test_sync_resolve_with_open_facts_stores_fact_ids():
    s = _make_story([
        {"fact_id": "f1", "status": "open", "kind": "test", "note": "",
         "measures": [], "rows": [], "files": ["a"], "origin": "check",
         "label": "f1", "severity": "high"},
        {"fact_id": "f2", "status": "open", "kind": "test", "note": "",
         "measures": [], "rows": [], "files": ["b"], "origin": "check",
         "label": "f2", "severity": "high"},
        {"fact_id": "f3", "status": "fixed", "kind": "test", "note": "",
         "measures": [], "rows": [], "files": ["c"], "origin": "check",
         "label": "f3", "severity": "high"},
    ])
    act(s, "resolve", "Fixed", date(2026, 12, 14))
    assert s["owner"]["facts"] == ["f1", "f2"]


# ---- engine.apply_action() ----------------------------------------------------------------

def test_apply_action_requires_id_and_action():
    status, body = engine.apply_action({"note": "hi"})
    assert status == 400
    assert "error" in body

    status, body = engine.apply_action({"id": "x"})
    assert status == 400

    status, body = engine.apply_action({"id": 123, "action": "resolve"})
    assert status == 400


def test_apply_action_invalid_note_type():
    status, body = engine.apply_action({"id": "x", "action": "confirm", "note": 42})
    assert status == 400
    assert "note" in body["error"]


def test_apply_action_story_not_found():
    status, body = engine.apply_action({"id": "no-such-story", "action": "confirm", "note": "ok"})
    assert status == 400
    assert "not found" in body["error"]


def test_apply_action_non_json():
    status, body = engine.apply_action("not a dict")
    assert status == 400
    assert "object" in body["error"]


def test_apply_action_success(office, monkeypatch):
    # Mock run_audits to populate a minimal story without running the full audit pipeline.
    _shared = {"stories": {
        "test-hours-1": {
            "id": "test-hours-1", "state": "Needs Attention", "kind": "hours",
            "finding": {"type": "hours", "title": "Hours issue", "detail": "Hours issue"},
            "facts": [{"fact_id": "f1", "kind": "hours", "status": "open",
                       "note": "", "measures": [], "rows": [], "files": ["dummy"],
                       "origin": "check", "label": "test", "severity": "high",
                       "anchors": [], "due": "2026-12-14", "topics": [],
                       "topics_from": "own", "dates": []}],
            "events": [], "conflicts": [], "owner": None, "resolved_on": None,
        }
    }}
    def _mock_run_audits():
        if not _shared["stories"]:
            _shared["stories"] = {"test-hours-1": {
                "id": "test-hours-1", "state": "Needs Attention", "kind": "hours",
                "finding": {"type": "hours", "title": "Hours issue", "detail": "Hours issue"},
                "facts": [{"fact_id": "f1", "kind": "hours", "status": "open",
                           "note": "", "measures": [], "rows": [], "files": ["dummy"],
                           "origin": "check", "label": "test", "severity": "high",
                           "anchors": [], "due": "2026-12-14", "topics": [],
                           "topics_from": "own", "dates": []}],
                "events": [], "conflicts": [], "owner": None, "resolved_on": None,
            }}
        engine.state["stories"] = _shared["stories"]
        engine.state["findings"] = []
        engine.state["audit_sources"] = {}
        engine.state["audit_error"] = None
    monkeypatch.setattr(engine, "run_audits", _mock_run_audits)

    stories = scan()
    sid = list(stories.keys())[0]

    status, body = engine.apply_action({"id": sid, "action": "resolve", "note": "Fixed it"})
    assert status == 200
    assert body["id"] == sid
    assert body["state"] == "Resolved"
    assert "Fixed it" in body["why"]


def test_apply_action_returns_200_and_why(office, monkeypatch):
    _shared = {"stories": {}}
    def _mock_run_audits():
        if not _shared["stories"]:
            _shared["stories"] = {"test-hours-1": {
                "id": "test-hours-1", "state": "Needs Attention", "kind": "hours",
                "finding": {"type": "hours", "title": "Hours issue", "detail": "Hours issue"},
                "facts": [{"fact_id": "f1", "kind": "hours", "status": "open",
                           "note": "", "measures": [], "rows": [], "files": ["dummy"],
                           "origin": "check", "label": "test", "severity": "high",
                           "anchors": [], "due": "2026-12-14", "topics": [],
                           "topics_from": "own", "dates": []}],
                "events": [], "conflicts": [], "owner": None, "resolved_on": None,
            }}
        engine.state["stories"] = _shared["stories"]
        engine.state["findings"] = []
        engine.state["audit_sources"] = {}
        engine.state["audit_error"] = None
    monkeypatch.setattr(engine, "run_audits", _mock_run_audits)
    stories = scan()
    sid = list(stories.keys())[0]

    status, body = engine.apply_action({"id": sid, "action": "resolve", "note": "Done"})
    assert status == 200
    assert body["state"] == "Resolved"

    # Re-open and confirm
    engine.apply_action({"id": sid, "action": "reopen", "note": None})
    stories = scan()
    assert stories[sid]["state"] != "Confirmed"

    status, body = engine.apply_action({"id": sid, "action": "confirm", "note": "Checked"})
    assert status == 200
    assert body["state"] == "Confirmed"


def test_apply_action_reopen_clears_owner(office, monkeypatch):
    _shared = {"stories": {}}
    def _mock_run_audits():
        if not _shared["stories"]:
            _shared["stories"] = {"test-hours-1": {
                "id": "test-hours-1", "state": "Needs Attention", "kind": "hours",
                "finding": {"type": "hours", "title": "Hours issue", "detail": "Hours issue"},
                "facts": [{"fact_id": "f1", "kind": "hours", "status": "open",
                           "note": "", "measures": [], "rows": [], "files": ["dummy"],
                           "origin": "check", "label": "test", "severity": "high",
                           "anchors": [], "due": "2026-12-14", "topics": [],
                           "topics_from": "own", "dates": []}],
                "events": [], "conflicts": [], "owner": None, "resolved_on": None,
            }}
        engine.state["stories"] = _shared["stories"]
        engine.state["findings"] = []
        engine.state["audit_sources"] = {}
        engine.state["audit_error"] = None
    monkeypatch.setattr(engine, "run_audits", _mock_run_audits)
    stories = scan()
    sid = list(stories.keys())[0]
    engine.apply_action({"id": sid, "action": "resolve", "note": "Fix"})
    assert stories[sid]["owner"]["action"] == "resolve"

    engine.apply_action({"id": sid, "action": "reopen", "note": None})
    stories = scan()
    assert stories[sid]["owner"] is None
