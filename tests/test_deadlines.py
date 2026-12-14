"""Test that extract() finds deadlines from the Larkspur demo."""
import json
import datetime
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import engine

ROOT = Path(__file__).resolve().parent.parent / "samples" / "larkspur-home-care"
LABELS_PATH = ROOT / "labels.json"


def test_deadlines(monkeypatch=None):
    labels = json.loads(LABELS_PATH.read_text())
    today = datetime.date.fromisoformat(labels["today"])

    # Patch the module global so date resolution uses the demo's "today".
    if monkeypatch:
        monkeypatch.setattr(engine, "TODAY", today)
    else:
        engine.TODAY = today

    deadlines = labels["deadlines"]

    # Group deadlines by their source file so we call extract() once per file.
    by_file = {}
    for dl in deadlines:
        by_file.setdefault(dl["source"], []).append(dl)

    # Extract once per distinct source.
    file_items = {}
    for rel in by_file:
        path = ROOT / "watched" / rel
        items, note, meta = engine.extract(path, rel)
        file_items[rel] = items

    # Check each deadline.
    found_ids = set()
    missed = []
    for dl in deadlines:
        items = file_items[dl["source"]]
        dues = {it.get("due") for it in items if it.get("due")}
        found = any(it.get("due") == dl["due"] for it in items)
        if found:
            found_ids.add(dl["id"])
        else:
            missed.append(dl["id"])
        # Summary line for pytest -s
        got = ", ".join(sorted(dues)) if dues else "(none)"
        status = "OK" if found else "MISSING"
        print(f"{dl['id']} ({status}) due={dl['due']} | got: {got}")

    assert len(found_ids) == len(deadlines) == 6, (
        f"Only {len(found_ids)}/6 deadlines found. Missed: {missed}. "
        + "; ".join(
            f"{dl['id']} expected {dl['due']}, got: "
            + ", ".join(sorted({it.get("due") for it in file_items[dl['source']] if it.get("due")}))
            for dl in deadlines if dl["id"] in missed
        )
    )


if __name__ == "__main__":
    test_deadlines()
    print("deadlines OK")
