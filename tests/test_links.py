"""Link findings to letters and emails that mention them. No model."""
import dataclasses
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import audits
import engine
from links import related

WATCHED = ROOT / "samples/larkspur-home-care/watched"


def test_links_match_labels(monkeypatch):
    monkeypatch.setattr(engine, "WATCHED", WATCHED)
    monkeypatch.setattr(engine, "TODAY", date(2026, 12, 14))
    findings = [
        {"id": engine.finding_id(f), **dataclasses.asdict(f)}
        for f in audits.run_all(WATCHED, date(2026, 12, 14))
    ]

    texts = {}
    for p in (WATCHED / "email").glob("*.eml"):
        texts[str(p.relative_to(WATCHED))] = engine.read_eml(p)
    for p in (WATCHED / "letters").glob("*.pdf"):
        texts[str(p.relative_to(WATCHED))] = engine.read_pdf(p)

    with open(ROOT / "samples/larkspur-home-care/labels.json") as f:
        labels = json.load(f)

    # Map label ids ("I2") → type from labels, since finding ids are hashes.
    id_to_type = {item["id"]: item["type"] for item in labels["findings"]}
    expected = {
        (id_to_type[link["finding"]], link["with"])
        for link in labels["cross_links"]
    }
    got = set()
    for finding in findings:
        for link in related(finding, texts):
            got.add((finding["type"], link["file"]))

    missing = expected - got
    extra = got - expected
    assert missing == set(), f"Missing cross_links: {missing}"
    assert extra == set(), f"Extra cross_links: {extra}"


def test_links_have_text_and_why(monkeypatch):
    monkeypatch.setattr(engine, "WATCHED", WATCHED)
    monkeypatch.setattr(engine, "TODAY", date(2026, 12, 14))
    findings = [
        {"id": engine.finding_id(f), **dataclasses.asdict(f)}
        for f in audits.run_all(WATCHED, date(2026, 12, 14))
    ]

    texts = {}
    for p in (WATCHED / "email").glob("*.eml"):
        texts[str(p.relative_to(WATCHED))] = engine.read_eml(p)
    for p in (WATCHED / "letters").glob("*.pdf"):
        texts[str(p.relative_to(WATCHED))] = engine.read_pdf(p)

    for finding in findings:
        for link in related(finding, texts):
            text = texts[link["file"]]
            assert link["words"].lower() in text.lower(), \
                f"'{link['words']}' not found in {link['file']}"
            assert link["why"], f"'why' is empty for {finding['id']} → {link['file']}"
