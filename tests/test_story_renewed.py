"""renewed(): is there proof that an expired credential or an ending authorization was renewed? No model."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_story_facts import FACTS, ROWS
from story_rules import renewed

TODAY = date(2026, 12, 14)
CPR, AUTH = FACTS["worked_with_expired_credential"], FACTS["authorization_ending"]


def creds(value, who="C06"):
    """The credentials export with one caregiver's CPR date replaced."""
    return {"creds": [{**r, "cpr_expires": value} if r["caregiver_id"] == who else dict(r) for r in ROWS["creds"]]}


def test_later_date_is_proof():
    got = renewed(CPR, creds("2028-12-13"), TODAY)
    assert got["status"] == "fixed"
    assert got["row"]["caregiver_id"] == "C06" and got["row"]["cpr_expires"] == "2028-12-13"
    assert "2026-11-30" in got["why"] and "2028-12-13" in got["why"]


@pytest.mark.parametrize("value", ["2026-11-30", "2026-11-01", "2026-12-13", "", None, "pending", "2027-02-31"])
def test_these_are_not_proof(value):
    """Same date, earlier date, later but already past, blank, and not a date."""
    got = renewed(CPR, creds(value), TODAY)
    assert got["status"] == "lost" and got["why"]


def test_says_why_it_is_not_proof():
    assert "already passed" in renewed(CPR, creds("2026-12-13"), TODAY)["why"]
    assert "still 2026-11-30" in renewed(CPR, creds("2026-11-30"), TODAY)["why"]


def test_valid_through_today_counts():
    assert renewed(CPR, creds("2026-12-14"), TODAY)["status"] == "fixed"


def test_only_this_caregiver_counts():
    assert renewed(CPR, creds("2030-01-01", who="C01"), TODAY)["status"] == "lost"
    gone = {"creds": [r for r in ROWS["creds"] if r["caregiver_id"] != "C06"]}
    got = renewed(CPR, gone, TODAY)
    assert got["status"] == "lost" and got["row"] is None


@pytest.mark.parametrize("rows", [{}, {"creds": []}])
def test_missing_export_changes_nothing(rows):
    got = renewed(CPR, rows, TODAY)
    assert got["status"] == "unknown" and got["row"] is None and got["why"]


def test_authorization():
    later = [{**r, "end_date": "2027-12-19"} if r["client_id"] == "K03" else r for r in ROWS["auths"]]
    assert renewed(AUTH, {"auths": later}, TODAY)["status"] == "fixed"
    assert renewed(AUTH, {"auths": ROWS["auths"]}, TODAY)["status"] == "lost"
    other = [{**r, "service_code": "OTHER"} if r["client_id"] == "K03" else r for r in later]
    assert renewed(AUTH, {"auths": other}, TODAY)["status"] == "lost"
