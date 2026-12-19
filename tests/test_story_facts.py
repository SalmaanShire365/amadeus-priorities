"""Facts, anchors and topics (STORIES.md section 3). No model is used."""
import dataclasses
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import audits
from story_rules import anchors_in, check_fact, document_fact, known_people, topics_in

W = ROOT / "samples/larkspur-home-care/watched"
SOURCES = {k: p for k, p in audits.find_sources(W).items() if p}
ROWS = {k: audits.read_xlsx(p) if p.suffix == ".xlsx" else audits.read_csv(p) for k, p in SOURCES.items()}
EXPORTS = {str(p.relative_to(W)): k for k, p in SOURCES.items()}
PEOPLE = known_people(ROWS)
FINDINGS = [{"id": "x", **dataclasses.asdict(f)} for f in audits.run_all(W, date(2026, 12, 14))]
FACTS = {f["type"]: check_fact(f, EXPORTS) for f in FINDINGS}


def have(anchors):
    return {(a["type"], a["key"], a["how"]) for a in anchors}


def doc(title, quote, text=None, file="email/2026-12-09_04.eml", match="exact", **extra):
    item = {"title": title, "kind": "task", "due": None, "evidence": quote, "status": "open", "done_note": None, **extra}
    return document_fact(item, file, text or quote, {"match": match, "start": 1, "end": 1, "context": []}, PEOPLE, False)


def test_ids_are_unique_and_ignore_hours():
    assert len({f["fact_id"] for f in FACTS.values()}) == 12
    overtime = next(f for f in FINDINGS if f["type"] == "overtime")
    changed = {**overtime, "keys": {**overtime["keys"], "hours": 99}}
    assert check_fact(changed, EXPORTS)["fact_id"] == FACTS["overtime"]["fact_id"]


@pytest.mark.parametrize("kind, named", [
    ("worked_with_expired_credential", {("Employee", "Ben Carter", "named"), ("Certification", "CPR", "named")}),
    ("credential_expiring", {("Employee", "James Okafor", "named"), ("Certification", "TB test", "named")}),
    ("overtime", {("Employee", "Maria Lopez", "named")}),
    ("overlapping_shifts", {("Employee", "Tom Becker", "named")}),
    ("authorization_ending", {("Client", "Ruth Lindqvist", "named")}),
    ("authorization_exceeded", {("Client", "Edith Marsh", "named")}),
    ("billed_without_visit", {("Claim", "CLM-2612-023", "named"), ("Client", "Walter Brandt", "named")}),
    ("billed_more_than_worked", {("Claim", "CLM-2612-010", "named"), ("Client", "Harold Voss", "named")}),
    ("rate_mismatch", {("Claim", "CLM-2612-011", "named"), ("Client", "Frank Delgado", "named")}),
    ("visit_not_billed", {("Visit", "V1022", "named"), ("Client", "Gloria Pham", "named")}),
    ("duplicate_vendor_invoice", {("Invoice", "INV-44817", "named")}),
    ("invoice_quantity_mismatch", {("Invoice", "INV-44802", "named")}),
])
def test_primary_anchors_use_names(kind, named):
    """Exactly these are primary; everything else in the rows is 'also'. People are names, never ids."""
    anchors = FACTS[kind]["anchors"]
    assert {a for a in have(anchors) if a[2] == "named"} == named
    assert all(a["how"] in ("named", "also") for a in anchors)
    pairs = [(a["type"], a["key"]) for a in anchors]
    assert len(pairs) == len(set(pairs))


def test_check_topics_and_due():
    assert FACTS["worked_with_expired_credential"]["topics"] == ["cpr"]
    assert FACTS["worked_with_expired_credential"]["due"] == "2026-11-30"
    assert FACTS["credential_expiring"]["topics"] == ["tb test"]
    assert FACTS["credential_expiring"]["due"] == "2026-12-24"
    assert FACTS["authorization_ending"]["due"] == "2026-12-19"
    assert FACTS["overtime"]["due"] is None
    assert {r["export"] for r in FACTS["billed_more_than_worked"]["rows"]} == {"claims", "visits"}


def test_check_measures_name_the_record():
    m = {x["label"]: x["value"] for x in FACTS["billed_more_than_worked"]["measures"]}
    assert m == {"Claim CLM-2612-010 bills 240 minutes": 240, "Visit V1010 lasted 180 minutes": 180}
    assert sorted(x["value"] for x in FACTS["rate_mismatch"]["measures"]) == [6.12, 6.5]
    assert "CLM-2612-011" in " ".join(x["label"] for x in FACTS["rate_mismatch"]["measures"])
    labels = " ".join(x["label"] for x in FACTS["invoice_quantity_mismatch"]["measures"])
    assert "INV-44802" in labels and "PO-1192" in labels
    assert FACTS["overtime"]["measures"] == []


@pytest.mark.parametrize("text, topic", [
    ("home care license renewal", "license"), ("your licence", "license"), ("Licensing Division", "license"),
    ("I can't work Wednesday", "shift"), ("I can’t work Wednesday", "shift"), ("cannot work", "shift"),
    ("nobody showed up", "visit"), ("no-show today", "visit"), ("Maria is over 40 hours", "overtime"),
    ("updated care plan", "authorization"), ("written plan of correction", "survey"),
    ("two appointments", "appointment"), ("new referrals", "referral"), ("incidents", "incident"),
])
def test_topics(text, topic):
    assert topic in topics_in(text)


def test_first_names():
    assert have(anchors_in("Maria is over 40 hours this week", PEOPLE)) == {("Employee", "Maria Lopez", "first name")}
    assert have(anchors_in("ask Maria\nThanks", PEOPLE)) == {("Employee", "Maria Lopez", "first name")}
    assert have(anchors_in("Call Maria Ortiz back", PEOPLE)) == set()
    assert have(anchors_in("the maria file", PEOPLE)) == set()
    two = {"Employee": {"Maria Lopez": "C01", "Maria Diaz": "C09"}, "Client": {}}
    assert anchors_in("Maria called", two) == []


def test_records_and_ids():
    got = have(anchors_in("C06 and K02: CLM-2611-087, INV-44817, NP-88213, PO-1195, V1010", PEOPLE))
    assert got == {("Employee", "Ben Carter", "named"), ("Client", "Harold Voss", "named"),
                   ("Claim", "CLM-2611-087", "named"), ("Invoice", "INV-44817", "named"), ("Invoice", "NP-88213", "named"),
                   ("Order", "PO-1195", "named"), ("Visit", "V1010", "named")}


def test_person_named_elsewhere_in_the_document():
    text = "My father Walter Brandt waited. Claim CLM-2612-023. Nobody showed up.\nPlease call me back."
    f = doc("Call Karen Brandt", "Please call me back.", text)
    assert have(f["anchors"]) == {("Client", "Walter Brandt", "document")}  # people only, not the claim number
    assert f["topics_from"] == "document" and "visit" in f["topics"]
    own = doc("Send care plan for Ruth Lindqvist", "her care plan", "Ruth Lindqvist and Walter Brandt")
    assert have(own["anchors"]) == {("Client", "Ruth Lindqvist", "named")}
    assert own["topics"] == ["authorization"] and own["topics_from"] == "own"


def test_document_fact_basics():
    f = doc("Pay Northstar", "Paid $1,240.00 for NP-88213", status="done", done_note="'paid'", due="2026-12-10")
    assert f["effect"] == "resolves" and f["money"] == 1240.0 and f["detail"] == "'paid'"
    assert f["dates"] == ["2026-12-09", "2026-12-10"] and f["files"] == ["email/2026-12-09_04.eml"]
    assert [doc("x", "y", match=m)["confidence"] for m in ("exact", "close", "missing")] == [0.95, 0.7, 0.2]
    assert doc("First title", "same quote")["fact_id"] == doc("Other title", "same quote")["fact_id"]


@pytest.mark.parametrize("quote, minutes", [("60 minutes", 60), ("1 hour", 60), ("45 min", 45), ("1.5 hours", 90), ("2 hrs", 120)])
def test_durations(quote, minutes):
    assert [m["value"] for m in doc("Visit", quote)["measures"] if m["what"] == "duration"] == [minutes]
