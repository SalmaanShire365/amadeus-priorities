"""Check audits.py against labels.json: every planted structured issue found, nothing extra."""
import json
from datetime import date
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from audits import run_all

ROOT = Path(__file__).resolve().parent.parent / "samples" / "larkspur-home-care"


def test_findings_match_labels():
    labels = json.loads((ROOT / "labels.json").read_text())
    today = date.fromisoformat(labels["today"])
    found = run_all(ROOT / "watched", today)
    expected = labels["findings"]

    got_types = sorted(f.type for f in found)
    want_types = sorted(e["type"] for e in expected)
    assert got_types == want_types, f"\n got: {got_types}\nwant: {want_types}"

    for e in expected:
        matches = [f for f in found if f.type == e["type"]]
        assert matches, e["id"]
        f = matches[0]
        for k in ("claim_id", "visit_id", "client_id", "caregiver_id", "invoice_number", "po_number"):
            if k in e["evidence"] and k in f.keys:
                assert f.keys[k] == e["evidence"][k], (e["id"], k, f.keys[k], e["evidence"][k])
        if "money_at_risk" in e:
            assert abs((f.money_at_risk or 0) - e["money_at_risk"]) < 0.01, (e["id"], f.money_at_risk, e["money_at_risk"])
        assert f.evidence, f"{e['id']} has no evidence"


if __name__ == "__main__":
    test_findings_match_labels()
    print("all 12 planted findings matched, no extras")
