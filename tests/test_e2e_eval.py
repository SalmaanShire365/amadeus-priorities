"""Unit tests for e2e_eval.py scoring functions.

Tests the pure scoring logic (no model, no temp copies) by constructing
minimal state dicts and label dicts, then verifying each scorer matches
or rejects correctly.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from e2e_eval import _score_findings, _score_deadlines, _score_emails, _score_cross_links, average_scores, score_run


# ---- helpers to build minimal state fragments ------------------------------------------

def _mk_finding(typ, keys):
    """Build a state finding dict with type+keys (no evidence needed for scoring)."""
    return {"type": typ, "keys": keys}


def _mk_deadline_label(title, source, due=None):
    return {"title": title, "source": source, "due": due}


# ---- _score_findings -----------------------------------------------------------------

class TestScoreFindings:
    def test_perfect_match(self):
        """label evidence must fully match state keys (not just type)."""
        labels = {"findings": [{"id": "I1", "type": "billed_more_than_worked", "evidence": {"claim_id": "CLM-01", "visit_id": "V1"}}]}
        state = {"findings": [_mk_finding("billed_more_than_worked", {"claim_id": "CLM-01", "visit_id": "V1"})]}
        matched, total, extras = _score_findings(state, labels)
        assert matched == 1
        assert total == 1
        assert extras == []

    def test_no_match_wrong_type(self):
        labels = {"findings": [{"id": "I1", "type": "billed_more_than_worked", "evidence": {"claim_id": "CLM-01"}}]}
        state = {"findings": [_mk_finding("visit_not_billed", {"visit_id": "V1"})]}
        matched, total, extras = _score_findings(state, labels)
        assert matched == 0
        assert total == 1
        assert len(extras) == 1

    def test_no_match_wrong_key(self):
        labels = {"findings": [{"id": "I1", "type": "billed_more_than_worked", "evidence": {"claim_id": "CLM-01"}}]}
        state = {"findings": [_mk_finding("billed_more_than_worked", {"claim_id": "CLM-99"})]}
        matched, total, extras = _score_findings(state, labels)
        assert matched == 0
        assert total == 1
        assert len(extras) == 1

    def test_multiple_labels_multiple_gots(self):
        labels = {
            "findings": [
                {"id": "I1", "type": "overtime", "evidence": {"caregiver_id": "C01", "hours": 42.0}},
                {"id": "I2", "type": "credential_expiring", "evidence": {"caregiver_id": "C02", "credential": "TB test"}},
            ]
        }
        state = {
            "findings": [
                _mk_finding("credential_expiring", {"caregiver_id": "C02", "credential": "TB test"}),
                _mk_finding("overtime", {"caregiver_id": "C01", "hours": 42.0}),
            ]
        }
        matched, total, extras = _score_findings(state, labels)
        assert matched == 2
        assert total == 2
        assert extras == []

    def test_extra_findings_counted(self):
        labels = {"findings": [{"id": "I1", "type": "overtime", "evidence": {"caregiver_id": "C01", "hours": 42.0}}]}
        state = {
            "findings": [
                _mk_finding("overtime", {"caregiver_id": "C01", "hours": 42.0}),
                _mk_finding("duplicate_vendor_invoice", {"invoice_number": "INV-999"}),
            ]
        }
        matched, total, extras = _score_findings(state, labels)
        assert matched == 1
        assert total == 1
        assert len(extras) == 1

    def test_label_evidence_has_extra_context(self):
        """Labels carry extra fields (email, amounts) the audit keys don't; the keys must all agree."""
        labels = {"findings": [{"id": "I2", "type": "billed_without_visit",
                                "evidence": {"claim_id": "CLM-2612-023", "email": "email/2026-12-09_04.eml"}}]}
        state = {"findings": [_mk_finding("billed_without_visit", {"claim_id": "CLM-2612-023"})]}
        matched, total, extras = _score_findings(state, labels)
        assert (matched, total, extras) == (1, 1, [])

    def test_finding_key_missing_from_label(self):
        labels = {"findings": [{"id": "I1", "type": "overtime", "evidence": {"caregiver_id": "C01"}}]}
        state = {"findings": [_mk_finding("overtime", {"caregiver_id": "C01", "hours": 42.0})]}
        matched, _, extras = _score_findings(state, labels)
        assert matched == 0
        assert len(extras) == 1

    def test_empty_labels(self):
        labels = {"findings": []}
        state = {"findings": [_mk_finding("overtime", {"caregiver_id": "C01", "hours": 42.0})]}
        matched, total, extras = _score_findings(state, labels)
        assert matched == 0
        assert total == 0
        assert len(extras) == 1  # extra still reported


# ---- _score_deadlines ----------------------------------------------------------------

class TestScoreDeadlines:
    def test_title_substring_match(self):
        """title_match is bidirectional substring: label in item or item in label."""
        labels = {"deadlines": [_mk_deadline_label("License renewal", "email/2026-12-09_01.eml")]}
        state = {"items": [{
            "title": "License renewal deadline — submit by Jan 15",
            "sources": [{"file": "email/2026-12-09_01.eml", "due": "2027-01-15"}],
        }]}
        matched, total = _score_deadlines(state, labels)
        assert matched == 1
        assert total == 1

    def test_title_reverse_substring_match(self):
        """Item title is substring of label title."""
        labels = {"deadlines": [_mk_deadline_label("License renewal deadline — submit by Jan 15", "email/2026-12-09_01.eml")]}
        state = {"items": [{
            "title": "License renewal deadline",
            "sources": [{"file": "email/2026-12-09_01.eml", "due": "2027-01-15"}],
        }]}
        matched, total = _score_deadlines(state, labels)
        assert matched == 1
        assert total == 1

    def test_source_file_filename_only(self):
        """Source matching compares filename only, not full path."""
        labels = {"deadlines": [_mk_deadline_label("Test item", "email/2026-12-09_04.eml")]}
        state = {"items": [{
            "title": "Test item",
            "sources": [{"file": "/some/deep/path/email/2026-12-09_04.eml", "due": "2026-12-20"}],
        }]}
        matched, total = _score_deadlines(state, labels)
        assert matched == 1
        assert total == 1

    def test_no_match_wrong_source(self):
        labels = {"deadlines": [_mk_deadline_label("Test item", "email/2026-12-09_01.eml")]}
        state = {"items": [{
            "title": "Test item",
            "sources": [{"file": "email/2026-12-09_04.eml"}],
        }]}
        matched, total = _score_deadlines(state, labels)
        assert matched == 0
        assert total == 1

    def test_no_match_wrong_title(self):
        labels = {"deadlines": [_mk_deadline_label("Submit license", "email/2026-12-09_01.eml")]}
        state = {"items": [{
            "title": "Send report to CEO",
            "sources": [{"file": "email/2026-12-09_01.eml"}],
        }]}
        matched, total = _score_deadlines(state, labels)
        assert matched == 0
        assert total == 1

    def test_reworded_title_matches_on_due_date(self):
        labels = {"deadlines": [_mk_deadline_label("Submit home care license renewal", "email/2026-12-09_01.eml", "2027-01-15")]}
        state = {"items": [{"title": "Renew the agency license",
                            "sources": [{"file": "email/2026-12-09_01.eml", "due": "2027-01-15"}]}]}
        assert _score_deadlines(state, labels) == (1, 1)

    def test_reworded_title_wrong_due_no_match(self):
        labels = {"deadlines": [_mk_deadline_label("Submit home care license renewal", "email/2026-12-09_01.eml", "2027-01-15")]}
        state = {"items": [{"title": "Renew the agency license",
                            "sources": [{"file": "email/2026-12-09_01.eml", "due": "2027-01-16"}]}]}
        assert _score_deadlines(state, labels) == (0, 1)

    def test_no_match_no_source(self):
        """Missing sources list means source_match is False."""
        labels = {"deadlines": [_mk_deadline_label("Test item", "email/2026-12-09_01.eml")]}
        state = {"items": [{"title": "Test item", "sources": []}]}
        matched, total = _score_deadlines(state, labels)
        assert matched == 0
        assert total == 1


# ---- _score_emails -------------------------------------------------------------------

class TestScoreEmails:
    def test_perfect_category_match(self):
        labels = {"email_digest": {"needs_action": ["email/test.eml"], "fyi": [], "ignore": []}}
        state = {"files": {"email/test.eml": {"email": {"category": "needs_action"}}}}
        matched, total = _score_emails(state, labels)
        assert matched == 1
        assert total == 1

    def test_wrong_category(self):
        labels = {"email_digest": {"needs_action": ["email/test.eml"], "fyi": [], "ignore": []}}
        state = {"files": {"email/test.eml": {"email": {"category": "fyi"}}}}
        matched, total = _score_emails(state, labels)
        assert matched == 0
        assert total == 1

    def test_missing_email_data_skipped(self):
        labels = {"email_digest": {"needs_action": ["email/test.eml"]}}
        state = {"files": {"email/test.eml": {"email": {"error": "read failed"}}}}
        matched, total = _score_emails(state, labels)
        assert matched == 0
        assert total == 1  # total still counts the label

    def test_empty_labels(self):
        labels = {"email_digest": {}}
        state = {"files": {}}
        matched, total = _score_emails(state, labels)
        assert matched == 0
        assert total == 0

    def test_no_email_meta(self):
        """Missing email field on file means no category."""
        labels = {"email_digest": {"needs_action": ["email/test.eml"]}}
        state = {"files": {"email/test.eml": {"hash": "abc", "text": "hi"}}}
        matched, total = _score_emails(state, labels)
        assert matched == 0
        assert total == 1


# ---- _score_cross_links -------------------------------------------------------------

# Story views carry the whole finding (as engine.story_views() returns); labels name findings by id.
_CROSS_LABEL_FINDINGS = [
    {"id": "I2", "type": "billed_without_visit", "evidence": {"claim_id": "CLM-2612-023", "email": "email/2026-12-09_04.eml"}},
    {"id": "I8", "type": "worked_with_expired_credential", "evidence": {"caregiver_id": "C06", "credential": "CPR"}},
]
_I2_FINDING = {"id": "6e9b585e0080", "type": "billed_without_visit", "keys": {"claim_id": "CLM-2612-023"}}
_I8_FINDING = {"id": "3bd7d8dbacdd", "type": "worked_with_expired_credential", "keys": {"caregiver_id": "C06", "credential": "CPR"}}


class TestScoreCrossLinks:
    def test_perfect_match(self):
        labels = {"findings": _CROSS_LABEL_FINDINGS, "cross_links": [{"finding": "I2", "with": "email/2026-12-09_04.eml"}]}
        state = {"_story_views": [{
            "finding": _I2_FINDING,
            "related": [{"file": "email/2026-12-09_04.eml", "words": "", "why": ""}],
        }]}
        matched, total = _score_cross_links(state, labels)
        assert matched == 1
        assert total == 1

    def test_missing_link(self):
        labels = {"findings": _CROSS_LABEL_FINDINGS, "cross_links": [{"finding": "I2", "with": "email/2026-12-09_04.eml"}]}
        state = {"_story_views": []}
        matched, total = _score_cross_links(state, labels)
        assert matched == 0
        assert total == 1

    def test_wrong_file(self):
        labels = {"findings": _CROSS_LABEL_FINDINGS, "cross_links": [{"finding": "I2", "with": "email/2026-12-09_04.eml"}]}
        state = {"_story_views": [{
            "finding": _I2_FINDING,
            "related": [{"file": "email/2026-12-09_01.eml", "words": "", "why": ""}],
        }]}
        matched, total = _score_cross_links(state, labels)
        assert matched == 0
        assert total == 1

    def test_multiple_links_partial(self):
        labels = {"findings": _CROSS_LABEL_FINDINGS, "cross_links": [
            {"finding": "I2", "with": "email/2026-12-09_04.eml"},
            {"finding": "I8", "with": "letters/2026-12-08_state_survey_correction_order.pdf"},
        ]}
        state = {"_story_views": [
            {"finding": _I2_FINDING, "related": [{"file": "email/2026-12-09_04.eml", "words": "", "why": ""}]},
            {"finding": _I8_FINDING, "related": [{"file": "email/2026-12-09_01.eml", "words": "", "why": ""}]},
        ]}
        matched, total = _score_cross_links(state, labels)
        assert matched == 1
        assert total == 2

    def test_no_story_views_key(self):
        labels = {"findings": _CROSS_LABEL_FINDINGS, "cross_links": [{"finding": "I2", "with": "email/test.eml"}]}
        state = {}
        matched, total = _score_cross_links(state, labels)
        assert matched == 0
        assert total == 1


# ---- average_scores ------------------------------------------------------------------

class TestAverageScores:
    def test_simple_average(self):
        scores = [
            {"findings": {"matched": 12, "total": 12, "extras": 0}},
            {"findings": {"matched": 12, "total": 12, "extras": 1}},
        ]
        avg = average_scores(scores)
        assert avg["findings"]["matched"] == 12.0
        assert avg["findings"]["total"] == 12.0
        assert avg["findings"]["extras"] == 0.5

    def test_deadline_average(self):
        scores = [
            {"deadlines": {"matched": 6, "total": 6}},
            {"deadlines": {"matched": 5, "total": 6}},
        ]
        avg = average_scores(scores)
        assert avg["deadlines"]["matched"] == 5.5
        assert avg["deadlines"]["total"] == 6.0

    def test_multiple_categories(self):
        scores = [
            {"findings": {"matched": 10, "total": 12}, "deadlines": {"matched": 4, "total": 6}},
            {"findings": {"matched": 12, "total": 12}, "deadlines": {"matched": 6, "total": 6}},
        ]
        avg = average_scores(scores)
        assert avg["findings"]["matched"] == 11.0
        assert avg["findings"]["total"] == 12.0
        assert avg["deadlines"]["matched"] == 5.0
        assert avg["deadlines"]["total"] == 6.0


# ---- score_run (integration of all scorers) ------------------------------------------

class TestScoreRun:
    def test_returns_all_keys(self):
        labels = {
            "findings": [],
            "deadlines": [],
            "email_digest": {},
            "cross_links": [],
        }
        state = {"findings": [], "items": [], "files": {}, "_story_views": []}
        result = score_run(state, labels)
        assert "findings" in result
        assert "deadlines" in result
        assert "emails" in result
        assert "cross_links" in result
        assert "quotes" in result

    def test_empty_run_zero_scores(self):
        labels = {"findings": [], "deadlines": [], "email_digest": {}, "cross_links": []}
        state = {"findings": [], "items": [], "files": {}, "_story_views": []}
        result = score_run(state, labels)
        assert result["findings"]["matched"] == 0
        assert result["findings"]["total"] == 0
        assert result["deadlines"]["matched"] == 0
        assert result["emails"]["matched"] == 0
        assert result["cross_links"]["matched"] == 0


if __name__ == "__main__":
    import inspect
    count = 0
    fail_count = 0

    for name in sorted(dir()):
        obj = globals()[name]
        if not inspect.isclass(obj):
            continue
        if not name.startswith("Test"):
            continue
        for method_name in dir(obj):
            if not method_name.startswith("test_"):
                continue
            method = getattr(obj, method_name)
            sig = inspect.signature(method)
            if "monkeypatch" in sig.parameters:
                continue
            instance = obj()
            try:
                method(instance)
                count += 1
                print(f"  PASS: {name}.{method_name}")
            except Exception as e:
                fail_count += 1
                print(f"  FAIL: {name}.{method_name} -> {type(e).__name__}: {e}")
                import traceback
                traceback.print_exc()

    print(f"\n{count} passed, {fail_count} failed")
    sys.exit(1 if fail_count else 0)
