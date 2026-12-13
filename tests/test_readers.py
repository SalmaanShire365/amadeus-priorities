"""Test read_pdf, read_docx, read_eml, read_xlsx in engine.py against sample files."""
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import read_pdf, read_docx, read_eml, read_xlsx

ROOT = Path(__file__).resolve().parent.parent / "samples" / "larkspur-home-care"

# actual sample file paths
PDF = ROOT / "watched" / "letters" / "2026-12-08_state_survey_correction_order.pdf"
EML = ROOT / "watched" / "email" / "2026-12-14_08.eml"
XLSX = ROOT / "watched" / "hr" / "caregiver_credentials.xlsx"


def test_read_pdf():
    text = read_pdf(PDF)
    assert len(text) > 100, f"PDF too short: {len(text)} chars"
    assert "state" in text.lower() or "survey" in text.lower() or "correction" in text.lower(), \
        f"PDF content looks empty: {text[:200]}"


def test_read_eml():
    text = read_eml(EML)
    assert len(text) > 50, f"EML too short: {len(text)} chars"
    assert any(w in text.lower() for w in ("subject", "from", "to", "date", "client", "needs")), \
        f"EML content looks empty: {text[:200]}"


def test_read_xlsx():
    text = read_xlsx(XLSX)
    assert len(text) > 50, f"XLSX too short: {len(text)} chars"
    assert "##" in text, "XLSX should have sheet headers"


def test_read_docx():
    # No DOCX sample exists; create a minimal one for the test
    from docx import Document
    tmp = ROOT / "watched" / "test_sample.docx"
    doc = Document()
    doc.add_paragraph("Larkspur Home Care coverage review dated 2026-12-10")
    doc.save(str(tmp))
    try:
        text = read_docx(tmp)
        assert len(text) > 10, f"DOCX too short: {len(text)} chars"
        assert "larkspur" in text.lower() or "coverage" in text.lower() or "review" in text.lower(), \
            f"DOCX content looks empty: {text[:200]}"
    finally:
        tmp.unlink(missing_ok=True)


def test_extract_routers():
    """Verify extract() routes correctly and returns items."""
    from engine import extract

    # Test PDF
    items, note, meta = extract(PDF, "letter.pdf")
    assert meta.get("reader") == "pypdf", f"Expected pypdf reader, got {meta.get('reader')}"
    assert isinstance(items, list), "extract should return list of items"

    # Test EML
    items, note, meta = extract(EML, "email.eml")
    assert meta.get("reader") == "email (stdlib)", f"Expected email reader, got {meta.get('reader')}"
    assert isinstance(items, list), "extract should return list of items"

    # Test XLSX
    items, note, meta = extract(XLSX, "hr.xlsx")
    assert meta.get("reader") == "openpyxl", f"Expected openpyxl reader, got {meta.get('reader')}"
    assert isinstance(items, list), "extract should return list of items"


if __name__ == "__main__":
    test_read_pdf()
    print("read_pdf OK")
    test_read_eml()
    print("read_eml OK")
    test_read_xlsx()
    print("read_xlsx OK")
    test_read_docx()
    print("read_docx OK")
    test_extract_routers()
    print("extract routers OK")
    print("all reader tests passed")
