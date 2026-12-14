"""story_state(): the rules in STORIES.md section 5, first match wins. No model."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from story_rules import story_state

TODAY = date(2026, 12, 14)


def check(severity="high", status="open"):
    return {"origin": "check", "effect": "concern", "severity": severity, "status": status, "kind": "x", "due": None,
            "flagged": False, "confidence": 1.0}


def doc(due=None, status="open", **extra):
    return {"origin": "document", "effect": "concern", "severity": None, "status": status, "kind": "task", "due": due,
            "flagged": False, "confidence": 0.95, **extra}


DONE = doc(effect="resolves")
CLASH = [{"why": "60 minutes and 30 minutes"}]


@pytest.mark.parametrize("facts, conflicts, owner, want", [
    ([check()], [], "resolve", "Resolved"),
    ([check()], CLASH, "dismiss", "Archived"),
    ([check()], CLASH, None, "Awaiting Review"),
    ([check(), DONE], [], None, "Awaiting Review"),
    ([check()], [], None, "Needs Attention"),
    ([check("medium")], [], None, "Needs Attention"),
    ([check("low")], [], None, "Monitoring"),
    ([check("low"), doc("2026-12-16")], [], None, "Needs Attention"),
    ([doc(confidence=0.2)], [], None, "Awaiting Review"),
    ([doc(flagged=True)], [], None, "Awaiting Review"),
    ([doc("2026-12-28")], [], None, "Needs Attention"),
    ([doc("2026-12-01")], [], None, "Needs Attention"),
    ([doc("2026-12-29")], [], None, "Monitoring"),
    ([doc()], [], None, "Needs Attention"),
    ([doc(kind="event")], [], None, "Monitoring"),
    ([doc(), doc("2027-01-15")], [], None, "Monitoring"),
    ([check(status="lost")], [], None, "Awaiting Review"),
    ([check(status="fixed"), doc(status="lost")], [], None, "Awaiting Review"),
    ([check(status="lost"), check()], [], None, "Needs Attention"),
    ([check(status="fixed")], [], None, "Resolved"),
    ([doc(status="fixed"), DONE], [], None, "Resolved"),
    ([check()], [], "confirm", "Confirmed"),
    ([check()], CLASH, "confirm", "Confirmed"),
    ([check("low")], [], "confirm", "Monitoring"),
    ([check(status="fixed")], [], "confirm", "Resolved"),
])
def test_first_rule_wins(facts, conflicts, owner, want):
    got = story_state(facts, conflicts, TODAY, owner=owner)
    assert got["state"] == want
    assert got["why"]


def test_archived_after_thirty_days():
    facts = [check(status="fixed")]
    assert story_state(facts, [], TODAY, resolved_on="2026-11-14")["state"] == "Resolved"
    assert story_state(facts, [], TODAY, resolved_on="2026-11-13")["state"] == "Archived"
    assert story_state([check()], [], TODAY, resolved_on="2026-11-13")["state"] == "Needs Attention"
