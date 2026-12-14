"""check_fixed(): a check stopped finding a problem. Is that proof it was fixed? STORIES.md section 7. No model."""
import copy
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_story_facts import FACTS, ROWS
from story_rules import check_fixed

TODAY = date(2026, 12, 14)
ROW_CHECKS = ["billed_more_than_worked", "billed_without_visit", "visit_not_billed", "authorization_exceeded", "rate_mismatch",
              "overlapping_shifts", "overtime", "duplicate_vendor_invoice", "invoice_quantity_mismatch"]


def without(export, column, value):
    return {**ROWS, export: [r for r in ROWS[export] if r[column] != value]}


@pytest.mark.parametrize("kind", ROW_CHECKS)
def test_every_record_still_there_is_proof(kind):
    got = check_fixed(FACTS[kind], ROWS, TODAY)
    assert got["status"] == "fixed" and got["why"]
    assert len(got["rows"]) >= 1


def test_shows_what_the_records_say_now():
    rows = copy.deepcopy(ROWS)
    next(c for c in rows["claims"] if c["claim_id"] == "CLM-2612-010")["units"] = "12"
    got = check_fixed(FACTS["billed_more_than_worked"], rows, TODAY)
    assert got["rows"][0]["units"] == "12"
    assert got["rows"][0]["claim_id"] == "CLM-2612-010" and got["rows"][1]["visit_id"] == "V1010"


@pytest.mark.parametrize("kind, export, column, value", [
    ("billed_more_than_worked", "claims", "claim_id", "CLM-2612-010"),
    ("billed_more_than_worked", "visits", "visit_id", "V1010"),
    ("billed_without_visit", "claims", "claim_id", "CLM-2612-023"),
    ("rate_mismatch", "rates", "payer", "MA-PCA"),
    ("duplicate_vendor_invoice", "invoices", "invoice_number", "INV-44817"),
    ("authorization_exceeded", "claims", "claim_id", "CLM-2612-005"),
])
def test_a_record_that_vanished_is_not_proof(kind, export, column, value):
    got = check_fixed(FACTS[kind], without(export, column, value), TODAY)
    assert got["status"] == "lost"
    assert got["why"] and "fixed" not in got["why"].lower()


@pytest.mark.parametrize("kind, export", [
    ("billed_without_visit", "visits"),  # its evidence is only a claim, but the check compared it with the visits
    ("visit_not_billed", "claims"),
    ("billed_more_than_worked", "claims"), ("invoice_quantity_mismatch", "pos"), ("overtime", "visits"),
])
@pytest.mark.parametrize("gone", [[], None])
def test_missing_export_changes_nothing(kind, export, gone):
    got = check_fixed(FACTS[kind], {**ROWS, export: gone}, TODAY)
    assert got["status"] == "unknown" and got["rows"] == [] and got["why"]


def test_one_copy_of_a_duplicate_removed_is_proof():
    rows = copy.deepcopy(ROWS)
    rows["invoices"].remove(next(r for r in rows["invoices"] if r["invoice_number"] == "INV-44817"))
    assert check_fixed(FACTS["duplicate_vendor_invoice"], rows, TODAY)["status"] == "fixed"


def test_renewals_need_a_later_date():
    for kind in ("worked_with_expired_credential", "credential_expiring", "authorization_ending"):
        got = check_fixed(FACTS[kind], ROWS, TODAY)
        assert got["status"] == "lost" and len(got["rows"]) == 1  # the record is there, with the old date
    rows = copy.deepcopy(ROWS)
    next(r for r in rows["creds"] if r["caregiver_id"] == "C06")["cpr_expires"] = "2028-12-12"
    got = check_fixed(FACTS["worked_with_expired_credential"], rows, TODAY)
    assert got["status"] == "fixed" and got["rows"][0]["cpr_expires"] == "2028-12-12"
    assert check_fixed(FACTS["worked_with_expired_credential"], {}, TODAY)["status"] == "unknown"
