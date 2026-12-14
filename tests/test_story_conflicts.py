"""conflicts(): records in one story that disagree. Show both, never pick a winner. STORIES.md section 6. No model."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_story_facts import FACTS, doc
from story_rules import conflicts


def labels(*facts):
    out = conflicts(list(facts))
    assert all(c["why"] and len(c["sides"]) == 2 for c in out)
    return [[side["label"] for side in c["sides"]] for c in out]


@pytest.mark.parametrize("kind, want", [
    ("billed_more_than_worked", [["Claim CLM-2612-010 bills 240 minutes", "Visit V1010 lasted 180 minutes"]]),
    ("rate_mismatch", [["Claim CLM-2612-011 bills at $6.50 a unit", "Contract rate is $6.12 a unit"]]),
    ("invoice_quantity_mismatch", [["Invoice INV-44802 bills 14", "Order PO-1192 asked for 10"]]),
    ("overtime", []), ("worked_with_expired_credential", []), ("duplicate_vendor_invoice", []),
])
def test_inside_one_check(kind, want):
    assert labels(FACTS[kind]) == want


def test_each_side_names_its_file():
    sides = conflicts([FACTS["billed_more_than_worked"]])[0]["sides"]
    assert [s["file"].split("/")[0] for s in sides] == ["billing", "timesheets"]
    sides = conflicts([doc("Visit", "60 minutes", file="a.txt"), doc("Visit", "30 minutes", file="b.txt")])[0]["sides"]
    assert sides == [{"label": "60 minutes", "file": "a.txt"}, {"label": "30 minutes", "file": "b.txt"}]


def test_two_notes_about_duration():
    a = doc("Visit", "she stayed 60 minutes", file="a.txt")
    assert labels(a, doc("Visit", "only 30 minutes", file="b.txt")) == [["60 minutes", "30 minutes"]]
    assert labels(a, doc("Visit", "1 hour", file="b.txt")) == []          # the same length in other words
    assert labels(a, doc("Visit", "30 minutes", file="a.txt")) == []      # one file describing two things
    assert labels(a, doc("Visit", "60 of the 90 minutes, 60 minutes", file="b.txt")) == []  # one value in common
    assert labels(a) == [] and labels() == []


def test_amounts_need_the_same_record_number():
    a = doc("Invoice", "NP-88213 total $1,240.00", file="a.txt")
    assert labels(a, doc("Invoice", "NP-88213 total $1,420.00", file="b.txt")) == [["$1,240.00", "$1,420.00"]]
    assert labels(a, doc("Invoice", "NP-88290 total $386.15", file="b.txt")) == []
    assert labels(a, doc("Invoice", "total $386.15", file="b.txt")) == []


def test_a_claim_total_is_not_a_rate():
    """The check compares rates per unit; a letter quotes the claim's total. Those are different things."""
    total = doc("Claim", "CLM-2612-011 total $156.00", file="a.txt")
    assert labels(FACTS["rate_mismatch"], total) == labels(FACTS["rate_mismatch"])


def test_fixed_facts_are_left_out():
    assert labels({**FACTS["billed_more_than_worked"], "status": "fixed"}) == []
    a, b = doc("Visit", "60 minutes", file="a.txt"), doc("Visit", "30 minutes", file="b.txt")
    assert labels(a, {**b, "status": "fixed"}) == [] and len(labels(a, {**b, "status": "open"})) == 1


def test_labels_are_for_the_thing_that_differs():
    a = doc("Invoice", "NP-88213, 60 minutes, $100.00", file="a.txt")
    b = doc("Invoice", "NP-88213, 60 minutes, $150.00", file="b.txt")
    assert labels(a, b) == [["$100.00", "$150.00"]]
