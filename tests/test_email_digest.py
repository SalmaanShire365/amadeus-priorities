"""Test email digest classification: 7 of 8 categories match labels.json; every quote is locatable."""
import json
import datetime
import os
from pathlib import Path

# Set env vars before importing engine so EMAIL_SYSTEM f-string captures them.
os.environ.setdefault("SPIKE_BUSINESS", "Larkspur Home Care, a home care agency")
os.environ.setdefault("SPIKE_TODAY", "2026-12-14")

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import engine

ROOT = Path(__file__).resolve().parent.parent / "samples" / "larkspur-home-care"
LABELS_PATH = ROOT / "labels.json"


def test_email_digest(monkeypatch):
    labels = json.loads(LABELS_PATH.read_text())
    today = datetime.date.fromisoformat(labels["today"])

    # Patch the module global so date resolution uses the demo's "today".
    monkeypatch.setattr(engine, "TODAY", today)

    email_digest = labels["email_digest"]
    expected = {}
    for cat, files in email_digest.items():
        if not isinstance(files, list):
            continue  # skip "notes"
        for f in files:
            expected[f] = cat

    matched = 0
    total = len(expected)

    for rel, exp_cat in sorted(expected.items()):
        path = ROOT / "watched" / rel
        items, note, meta = engine.extract(path, rel)
        email = meta.get("email")
        assert email is not None and "error" not in email, f"{rel}: email classification failed — {email}"
        got_cat = email["category"]
        if got_cat == exp_cat:
            matched += 1
        else:
            print(f"MISMATCH {rel}: expected={exp_cat}, got={got_cat}, summary={email.get('summary')!r}")

        # Every quote must be locatable.
        quote = email.get("quote", "")
        if quote:
            loc = engine.locate(rel, quote)
            assert loc["match"] != "missing", f"{rel}: quote not found in file — {quote!r}"

    assert matched >= 7, f"Only {matched}/{total} categories matched; expected >= 7"
