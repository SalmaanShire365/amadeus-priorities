"""Tests for digest.render(): escaping, sections, and exclusion logic."""
import copy
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from audits import run_all, Finding
import engine


# ---- helpers ------------------------------------------------------------------

def _make_state(findings=None, items=None, stories=None, files=None,
                audit_sources=None, audit_error=None, business=None, actions=None):
    """Build a minimal state dict like the engine does."""
    return {
        "business": business or "Test Agency",
        "findings": findings or [],
        "items": items or [],
        "stories": stories or {},
        "files": files or {},
        "audit_sources": audit_sources or {},
        "audit_error": audit_error,
        "actions": actions or {},
    }


def _f(id_, type_, severity, money=None, detail=""):
    return {
        "id": id_, "type": type_, "severity": severity,
        "title": f"{type_} alert", "detail": detail,
        "evidence": [], "money_at_risk": money, "keys": [],
    }


def _i(title, kind="deadline", status="open", days=None, due=None,
       category=None, subject=None, from_addr=None, ask=None):
    it = {
        "title": title, "kind": kind, "status": status,
        "priority": "normal", "days": days, "due": due,
        "owner": None, "sources": [],
    }
    if category:
        it["category"] = category
    if subject:
        it["subject"] = subject
    if from_addr:
        it["from"] = from_addr
    if ask:
        it["ask"] = ask
    return it


# ---- render basics -------------------------------------------------------------

def test_render_no_script_tags():
    """Output must contain no <script> or </script> substrings."""
    from digest import render
    html = render(_make_state(), date(2026, 12, 14))
    assert "<script" not in html.lower()
    assert "</script" not in html.lower()


def test_render_escapes_html_in_filenames():
    """A filename containing <script> must be escaped, not executed."""
    from digest import render
    html = render(
        _make_state(
            files={"<script>alert(1)</script>.csv": {"hash": None}},
        ),
        date(2026, 12, 14),
    )
    assert "&lt;script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_render_business_name_escaped():
    """Business name with angle brackets must be escaped."""
    from digest import render
    html = render(_make_state(business="Acme <Co> & Sons"), date(2026, 12, 14))
    assert "Acme &lt;Co&gt; &amp; Sons" in html


def test_render_footer_present():
    """Footer disclaimer must appear verbatim (but escaped text is ok)."""
    from digest import render
    html = render(_make_state(), date(2026, 12, 14))
    assert "Clearview reads your files" in html


def test_render_date_appears():
    """Today's date must appear in the header."""
    from digest import render
    today = date(2026, 5, 3)
    html = render(_make_state(), today)
    assert "2026-05-03" in html


# ---- high findings section -----------------------------------------------------

def test_high_findings_sorted_by_money_desc():
    """High findings sorted by money_at_risk descending."""
    from digest import render
    findings = [
        _f("a", "type_a", "high", money=10.0, detail="low money"),
        _f("b", "type_b", "high", money=100.0, detail="high money"),
        _f("c", "type_c", "high", money=50.0, detail="mid money"),
    ]
    html = render(_make_state(findings=findings), date(2026, 12, 14))
    pos = [html.find(f) for f in ["high money", "mid money", "low money"]]
    assert pos == sorted(pos)


def test_excludes_resolved_and_archived_stories():
    """High findings linked to Resolved/Archived stories are skipped."""
    from digest import render
    findings = [
        _f("open-f", "type_a", "high", money=50.0),
        _f("done-f", "type_b", "high", money=80.0),
    ]
    stories = {
        "open-f": {"state": "Flagged"},
        "done-f": {"state": "Resolved"},
    }
    html = render(_make_state(findings=findings, stories=stories), date(2026, 12, 14))
    assert "type_a alert" in html
    assert "type_b alert" not in html

    stories["done-f"]["state"] = "Archived"
    html2 = render(_make_state(findings=findings, stories=stories), date(2026, 12, 14))
    assert "type_b alert" not in html2


def test_non_high_findings_not_in_high_section():
    """Medium/low findings do not appear in the high findings table."""
    from digest import render
    findings = [
        _f("m1", "type_a", "medium", money=5.0),
        _f("h1", "type_b", "high", money=10.0),
    ]
    html = render(_make_state(findings=findings), date(2026, 12, 14))
    assert "high findings" in html.lower()
    # The high finding title should be in the table rows
    assert "type_b alert" in html
    # medium finding should not be in the high findings table
    assert "type_a alert" not in html


# ---- deadlines section ---------------------------------------------------------

def test_deadlines_include_overdue_and_next_10():
    """Deadlines with days < 0 and days 0..10 appear; done deadlines don't."""
    from digest import render
    items = [
        _i("Overdue task", days=-5, due="2026-12-09"),
        _i("Due tomorrow", days=1, due="2026-12-15"),
        _i("Due in 10 days", days=10, due="2026-12-24"),
        _i("Due in 11 days", days=11, due="2026-12-25"),
        _i("Done task", days=-2, due="2026-12-12", status="done"),
        _i("Not a deadline", kind="task", days=3),
    ]
    html = render(_make_state(items=items), date(2026, 12, 14))
    assert "Overdue task" in html
    assert "Due tomorrow" in html
    assert "Due in 10 days" in html
    assert "Due in 11 days" not in html
    assert "Done task" not in html
    assert "Not a deadline" not in html


# ---- emails section ------------------------------------------------------------

def test_emails_needing_action_shown():
    """Emails the model marked needs_action appear; others do not."""
    from digest import render
    state = _make_state(items=[])
    state["files"] = {  # the shape extract() really saves
        "email/a.eml": {"hash": "1", "items": [], "email": {"category": "needs_action", "subject": "Invoice query",
                        "from": "vendor@example.com", "due": "2026-12-16", "ask": "Confirm PO"}},
        "email/b.eml": {"hash": "2", "items": [], "email": {"category": "fyi", "subject": "FYI memo"}},
    }
    html = render(state, date(2026, 12, 14))
    assert "Invoice query" in html
    assert "vendor@example.com" in html
    assert "Confirm PO" in html
    assert "FYI memo" not in html
    assert "FYI" not in html


def test_empty_emails_shows_placeholder():
    """When no emails need action, a placeholder text appears."""
    from digest import render
    items = [_i("just a task", kind="task")]
    html = render(_make_state(items=items), date(2026, 12, 14))
    assert "No emails need action right now" in html


# ---- what could not be checked -------------------------------------------------

def test_missing_export_in_sources():
    """Keys with None path in audit_sources appear as missing exports."""
    from digest import render
    html = render(
        _make_state(audit_sources={"timesheets": None, "billing": "billing/claims.csv"}),
        date(2026, 12, 14),
    )
    assert "<code>timesheets</code>" in html
    assert "billing" not in html


def test_audit_error_shown():
    """audit_error appears in 'what could not be checked'."""
    from digest import render
    html = render(
        _make_state(audit_error="ValueError: bad header"),
        date(2026, 12, 14),
    )
    assert "Audit error:" in html
    assert "ValueError" in html


def test_files_with_null_hash_shown():
    """Files whose hash is None (could not read) appear in 'what could not be checked'."""
    from digest import render
    html = render(
        _make_state(files={
            "letters/scan.pdf": {"hash": None},
            "notes/ok.txt": {"hash": "abc123"},
        }),
        date(2026, 12, 14),
    )
    assert "Could not read:" in html
    assert "scan.pdf" in html
    assert "ok.txt" not in html


def test_no_issues_shows_nothing_missed():
    """Clean state shows 'Nothing missed.'."""
    from digest import render
    html = render(_make_state(), date(2026, 12, 14))
    assert "Nothing missed." in html


# ---- integration: run audits on sample data, add hand-made items ---------------

def test_integration_with_sample_data(monkeypatch):
    """Run audits on the Larkspur sample, add items, check the output."""
    from digest import render
    watch = ROOT / "samples" / "larkspur-home-care" / "watched"
    today = date(2026, 12, 14)

    monkeypatch.setattr(engine, "WATCHED", watch)
    monkeypatch.setattr(engine, "TODAY", today)
    engine.run_audits()

    state = copy.deepcopy(engine.state)
    state["business"] = "Larkspur Home Care, a home care agency"

    # Add hand-made deadline items for testing
    state["items"].extend([
        _i("Overdue: file taxes", days=-3, due="2026-12-11"),
        _i("Due in 5 days: renew insurance", days=5, due="2026-12-19"),
        _i("Due in 30 days: annual review", days=30, due="2027-01-13"),
    ])

    # Add a file whose name has HTML special chars (to test escaping)
    state["files"]["<script>hack.js"] = {"hash": None}

    # Add a Resolved story to test exclusion
    state["stories"]["I1"] = {"state": "Resolved", "finding": state["findings"][0]}

    html = render(state, today)

    # Business name present
    assert "Larkspur Home Care" in html

    # Overdue and due-in-5 appear; due-in-30 does not
    assert "Overdue: file taxes" in html
    assert "Due in 5 days: renew insurance" in html
    assert "Due in 30 days: annual review" not in html

    # Resolved finding I1 is excluded from high findings
    # I1 is "billed_more_than_worked" — check it's not in the high table
    assert "billed_more_than_worked" not in html

    # HTML escaping: the script tag filename is escaped
    assert "&lt;script&gt;" in html
    assert "<script>" not in html

    # No script tags at all
    assert "<script" not in html.lower()

    # Footer present
    assert "Clearview reads your files" in html

    # High findings present (at least the remaining ones)
    assert "High findings" in html

    # Money at risk section shows something if there are high findings left
    high_findings = [f for f in state["findings"]
                     if f.get("severity") == "high" and f.get("id") != "I1"]
    if high_findings:
        assert "$" in html


# ---- settled items filtering ---------------------------------------------------

def test_settled_deadlines_excluded():
    """Deadlines whose id is in actions with done/dismiss are excluded."""
    from digest import render
    items = [
        {"id": 1, "title": "File taxes", "kind": "deadline", "status": "open", "days": 3, "due": "2026-12-17", "sources": []},
        {"id": 2, "title": "Renew insurance", "kind": "deadline", "status": "open", "days": 5, "due": "2026-12-19", "sources": []},
    ]
    state = _make_state(
        items=items,
        actions={"2": {"action": "done", "note": "Paid", "at": "2026-12-14"}},
    )
    html = render(state, date(2026, 12, 14))
    assert "File taxes" in html
    assert "Renew insurance" not in html


def test_settled_dismiss_excluded():
    """Dismissed items are also excluded from the digest."""
    from digest import render
    items = [
        {"id": 1, "title": "Call vendor", "kind": "deadline", "status": "open", "days": 2, "due": "2026-12-16", "sources": []},
    ]
    state = _make_state(
        items=items,
        actions={"1": {"action": "dismiss", "note": "Not needed", "at": "2026-12-14"}},
    )
    html = render(state, date(2026, 12, 14))
    assert "Call vendor" not in html
