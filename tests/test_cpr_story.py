"""One CPR story goes from flagged to resolved, with proof, and survives a restart. No model."""
import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine

SAMPLE = ROOT / "samples/larkspur-home-care"
RENEWED = SAMPLE / "demo/caregiver_credentials_2026-12-14.xlsx"


@pytest.fixture
def office(monkeypatch, tmp_path):
    for folder in ("hr", "timesheets", "billing", "reference"):
        shutil.copytree(SAMPLE / "watched" / folder, tmp_path / folder)
    monkeypatch.setattr(engine, "WATCHED", tmp_path)
    monkeypatch.setattr(engine, "TODAY", date(2026, 12, 14))
    monkeypatch.setitem(engine.state, "stories", {})
    monkeypatch.setitem(engine.state, "files", {})
    return tmp_path


def scan():
    engine.run_audits()
    stories = engine.state["stories"]
    assert "cpr-C06" in stories
    return stories["cpr-C06"]


def set_cpr(office, value):
    path = office / "hr/caregiver_credentials.xlsx"
    wb = openpyxl.load_workbook(path)
    row = next(r for r in wb.active.iter_rows(min_row=2) if r[0].value == "C06")
    col = [str(c.value).lower().replace(" ", "_") for c in wb.active[1]].index("cpr_expires")
    row[col].value = value
    wb.save(path)


def test_flagged_then_resolved(office):
    s = scan()
    assert s["state"] == "Needs Attention" and s["person"] == "Ben Carter" and "2026-11-30" in s["why"]
    shutil.copy(RENEWED, office / "hr")
    s = scan()
    assert s["state"] == "Resolved" and s["resolved_on"] == "2026-12-14"
    assert s["facts"][0]["proof"]["file"] == f"hr/{RENEWED.name}"
    assert "2026-11-30" in s["why"] and s["facts"][0]["proof"]["row"]["cpr_expires"] in s["why"]
    assert s["facts"][0]["rows"][0]["row"]["cpr_expires"] == "2026-11-30"  # the old proof is kept
    assert [e["on"] for e in s["events"]] == sorted(e["on"] for e in s["events"])


def test_scanning_again_adds_nothing(office):
    before = json.dumps(scan())
    assert json.dumps(scan()) == before
    shutil.copy(RENEWED, office / "hr")
    before = json.dumps(scan())
    engine.state["stories"] = json.loads(json.dumps(engine.state["stories"]))  # a restart
    assert json.dumps(scan()) == before


def test_silence_is_not_resolution(office):
    """Ben's visits leave the export, so the check goes quiet, but his certificate is still expired."""
    scan()
    visits = next((office / "timesheets").glob("*.csv"))
    visits.write_text("\n".join(l for l in visits.read_text().splitlines() if ",C06," not in l) + "\n")
    assert scan()["state"] == "Awaiting Review"
    shutil.copy(RENEWED, office / "hr")
    assert scan()["state"] == "Resolved"


def test_missing_or_broken_export_changes_nothing(office):
    before = json.dumps(scan())
    creds = office / "hr/caregiver_credentials.xlsx"
    good = creds.read_bytes()
    creds.unlink()
    assert json.dumps(scan()) == before
    creds.write_bytes(b"not a spreadsheet")
    assert json.dumps(scan()) == before and engine.state["audit_error"]
    creds.write_bytes(good)
    assert json.dumps(scan()) == before


def test_a_past_date_does_not_resolve_and_a_relapse_reopens(office):
    scan()
    set_cpr(office, "2026-12-13")
    assert scan()["state"] == "Awaiting Review"
    set_cpr(office, "2028-12-13")
    assert scan()["state"] == "Resolved"
    set_cpr(office, "2026-11-30")
    s = scan()
    assert s["state"] == "Needs Attention" and s["resolved_on"] is None


def test_renewed_for_only_two_weeks_still_needs_attention(office):
    scan()
    set_cpr(office, "2026-12-28")
    s = scan()
    assert s["state"] == "Needs Attention" and [f["status"] for f in s["facts"]] == ["fixed", "open"]
    assert "2026-12-28" in s["why"]


def test_archived_later(office, monkeypatch):
    scan()
    shutil.copy(RENEWED, office / "hr")
    scan()
    monkeypatch.setattr(engine, "TODAY", date(2026, 12, 14) + timedelta(days=31))
    engine.run_audits()
    assert engine.state["stories"]["cpr-C06"]["state"] == "Archived"


def test_state_letter_is_related_but_never_decides(office):
    scan()
    letter = "letters/2026-12-08_state_survey_correction_order.pdf"
    text = engine.read_pdf(SAMPLE / "watched" / letter)
    engine.state["files"] = {letter: {"text": text, "items": []}}
    views = engine.story_views()
    cpr_view = next(v for v in views if v["id"] == "cpr-C06")
    assert [r["file"] for r in cpr_view["related"]] == [letter]
    assert cpr_view["related"][0]["match"] == "exact" and cpr_view["state"] == "Needs Attention"
    assert "related" not in engine.state["stories"]["cpr-C06"]
