"""Test notice-relative deadline support in dates.py — no model calls."""

import datetime
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dates

ROOT = Path(__file__).resolve().parent.parent / "samples" / "larkspur-home-care"


def test_1_real_sample_email():
    """Notice-relative from the real Larkspur email (case 1)."""
    text = (ROOT / "watched" / "email" / "2026-12-10_03.eml").read_text()
    due, note = dates.due_for(
        "within 30 days of this notice",
        text,
        "Corrected claims must be resubmitted within 30 days of this notice.",
        "email/2026-12-10_03.eml",
    )
    assert due == datetime.date(2027, 1, 9)
    assert "30 days from the notice" in note


def test_2_made_up_letter():
    """Letter with a written date line, no file-name date (case 2)."""
    text = (
        "Acme Health Plan\n"
        "March 3, 2026\n"
        "Dear provider,\n"
        "Please reply within fourteen (14) days of the date of this letter.\n"
    )
    due, note = dates.due_for(
        "within fourteen (14) days of the date of this letter",
        text,
        "Please reply within fourteen (14) days of the date of this letter.",
        "letters/reply.txt",
    )
    assert due == datetime.date(2026, 3, 17)
    assert "14 days from the notice" in note


def test_3_business_days():
    """3 business days from Friday skips Sat/Sun (case 3)."""
    text = (
        "From: someone@example\n"
        "Date: Fri, 11 Dec 2026 09:00:00 -0600\n"
        "Subject: Reminder\n\n"
        "No later than 3 business days from this email.\n"
    )
    due, note = dates.due_for(
        "no later than 3 business days from this email",
        text,
        "No later than 3 business days from this email.",
        "",
    )
    assert due == datetime.date(2026, 12, 16)
    assert "days from the notice" in note


def test_4_weeks():
    """2 weeks after a Tuesday notice (case 4)."""
    text = (
        "Date: Tue, 01 Dec 2026 10:00:00 -0600\n"
        "Subject: Notice\n\n"
        "Respond within 2 weeks after this notice.\n"
    )
    due, note = dates.due_for(
        "2 weeks after this notice",
        text,
        "Respond within 2 weeks after this notice.",
        "",
    )
    assert due == datetime.date(2026, 12, 15)
    assert "weeks from the notice" in note


def test_5_compound_number_word():
    """Compound number word: twenty-one (case 5)."""
    result = dates.notice_offset("within twenty-one days of this notice")
    assert result == (21, "days", False)


def test_6_unknown_date():
    """No Date header, no date line, mtime present — must not guess (case 6)."""
    text = "This is a letter with no date whatsoever.\n"
    mtime = 1765000000  # 2025-12-05
    due, note = dates.due_for(
        "within 30 days of this notice",
        text,
        "This is a letter with no date whatsoever.",
        "letters/notice.txt",
        mtime=mtime,
    )
    assert due is None
    assert "isn't known" in note.lower()


def test_7_date_not_on_a_line():
    """A date embedded in running text must NOT become the letter date (case 7)."""
    text = "Acme\nAmount due 2026-12-30\nhello"
    d, how = dates.document_date(text, "")
    assert d is None
    assert how == "no date on the email or letter"


def test_8_no_reference_or_zero():
    """notice_offset rejects no-reference and zero-length offsets (case 8)."""
    assert dates.notice_offset("within 30 days") is None
    assert dates.notice_offset("within 0 days of this notice") is None


def test_9_existing_resolve_friday():
    """Existing resolve behaviour unchanged (case 9)."""
    # 2026-12-14 is Monday; "Friday" → next Friday = Dec 18
    result, note = dates.resolve("Friday", datetime.date(2026, 12, 14))
    assert result == datetime.date(2026, 12, 18)


if __name__ == "__main__":
    for _name in [
        "test_1_real_sample_email",
        "test_2_made_up_letter",
        "test_3_business_days",
        "test_4_weeks",
        "test_5_compound_number_word",
        "test_6_unknown_date",
        "test_7_date_not_on_a_line",
        "test_8_no_reference_or_zero",
        "test_9_existing_resolve_friday",
    ]:
        globals()[_name]()
    print("notice dates OK")
