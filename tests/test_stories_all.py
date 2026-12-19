"""Every audit finding becomes a story, and stories change state across scans, closed only with proof. No model."""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine

SAMPLE = ROOT / "samples/larkspur-home-care"
CLAIMS = "billing/claims_batch_2026-12-13.csv"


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


def edit_claims(office, change):
    """change(fields) returns the new fields for a row, or None to delete it. Keeps the file's own format."""
    path = office / CLAIMS
    head, *lines = path.read_text().splitlines()
    out = [head]
    for line in lines:
        fields = change(line.split(","))
        if fields is not None:
            out.append(",".join(fields))
    path.write_text("\n".join(out) + "\n")


def test_first_scan(office):
    stories = scan()
    assert len(stories) == 12
    assert [e for s in stories.values() for e in s["events"] if e["history"] is False] == []
    assert story(stories, "overtime-")["state"] == "Monitoring"
    assert stories["cpr-C06"]["state"] == "Needs Attention"
    billed = story(stories, "billed-more-than-worked-")
    assert billed["state"] == "Awaiting Review"
    assert [s["label"] for s in billed["conflicts"][0]["sides"]] == [
        "Claim CLM-2612-010 bills 240 minutes", "Visit V1010 lasted 180 minutes"]


def test_fixed_claim_resolves_with_proof(office):
    scan()

    def twelve_units(f):
        if f[0] == "CLM-2612-010":
            f[8], f[10] = "12", f"{12 * float(f[9]):.2f}"
        return f

    edit_claims(office, twelve_units)
    stories = scan()
    billed = story(stories, "billed-more-than-worked-")
    assert billed["state"] == "Resolved"
    fact = billed["facts"][0]
    assert fact["status"] == "fixed" and fact["proof"]["rows"]
    passes = [e for e in billed["events"] if e["what"] == "The check passes on the same records"]
    assert len(passes) == 1 and passes[0]["history"] is False


def test_deleted_claim_needs_review(office):
    scan()
    edit_claims(office, lambda f: None if f[0] == "CLM-2612-023" else f)
    stories = scan()
    gone = story(stories, "billed-without-visit-")
    assert gone["state"] == "Awaiting Review"
    assert "CLM-2612-023" in gone["why"]


def test_scanning_twice_changes_nothing(office):
    first = json.dumps(scan(), sort_keys=True)
    assert json.dumps(scan(), sort_keys=True) == first
