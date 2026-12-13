"""The engine puts every audit finding in state, with ids that survive a re-scan. No model is used."""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine


def run(monkeypatch, folder):
    monkeypatch.setattr(engine, "WATCHED", folder)
    monkeypatch.setattr(engine, "TODAY", date(2026, 12, 14))
    engine.run_audits()
    return engine.state


def test_findings_reach_state(monkeypatch):
    s = run(monkeypatch, ROOT / "samples/larkspur-home-care/watched")
    ids = [f["id"] for f in s["findings"]]
    assert s["audit_error"] is None
    assert len(ids) == len(set(ids)) == 12
    assert all(f["evidence"] for f in s["findings"])
    assert all(s["audit_sources"].values())
    json.dumps(s["findings"])
    assert ids == [f["id"] for f in run(monkeypatch, ROOT / "samples/larkspur-home-care/watched")["findings"]]


def test_broken_export_is_reported(monkeypatch, tmp_path):
    for name, text in {"timesheets/a.csv": "visit_id\nV1\n", "billing/b.csv": "claim_id\nC1\n"}.items():
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text(text)
    s = run(monkeypatch, tmp_path)
    assert s["findings"] == [] and s["audit_error"]


def test_only_exports_in_their_place_skip_the_model():
    assert engine.is_export("billing/claims_batch_2026-12-13.csv")
    assert engine.is_export("hr/caregiver_credentials.xlsx")
    assert not engine.is_export("added/billing/claims.csv")  # the audits don't look there, so the model still reads it
    assert not engine.is_export("email/2026-12-09_04.eml")
