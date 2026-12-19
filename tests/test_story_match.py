"""match_score(): does this fact belong to that story? STORIES.md section 4. No model."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_story_facts import FACTS, W, doc
import engine
from story_rules import match_score

EMAIL = {p.name: engine.read_eml(p) for p in (W / "email").glob("*.eml")}


def mail(name, title, quote, **extra):
    return doc(title, quote, EMAIL[name], file=f"email/{name}", **extra)


def score(fact, *story):
    got = match_score(fact, list(story))
    assert got["score"] == sum(r["points"] for r in got["reasons"])
    assert all(r["why"] for r in got["reasons"])
    return got["score"], got["attach"]


CALL = mail("2026-12-09_04.eml", "Call Karen Brandt", "Please call me back.")
PLAN = mail("2026-12-11_02.eml", "Send care plan for Ruth Lindqvist", "I need her updated care plan", due="2026-12-18")
MARIA = mail("2026-12-14_08.eml", "Double-check Maria's overtime", "please double-check her overtime")
SHEETS = mail("2026-12-14_08.eml", "Approve timesheets", "timesheets have to be approved by Wednesday", due="2026-12-16")
COVER = mail("2026-12-13_05.eml", "Cover Aisha Noor's shift", "can't work Wednesday the 16th", due="2026-12-16")
REPLY = mail("2026-12-13_05.eml", "Reply to Aisha Noor", "Sorry for the short notice.")


@pytest.mark.parametrize("fact, story, want", [
    (CALL, "billed_without_visit", (75, True)),       # person elsewhere in the email 40, topic 25, dates 10
    (PLAN, "authorization_ending", (90, True)),       # named 50, topic 30, dates 10
    (MARIA, "overtime", (80, True)),                  # first name 40, topic 30, dates 10
    (SHEETS, "overtime", (50, False)),                # same person and week, but payroll is another subject
    (PLAN, "authorization_exceeded", (40, False)),    # topic 30, dates 10, but another client
    (COVER, "worked_with_expired_credential", (10, False)),
])
def test_larkspur(fact, story, want):
    assert score(fact, FACTS[story]) == want


def test_same_letter_and_person_count_once():
    assert score(REPLY, COVER) == (85, True)  # person 50 (not plus 40 for the same email), topic 25, dates 10


def test_record_numbers():
    a = doc("Pay Northstar NP-88213", "invoice NP-88213 is due", file="a.txt")
    b = doc("Paid Northstar", "paid invoice NP-88213", file="b.txt")
    c = doc("Pay Northstar NP-88290", "invoice NP-88290 is due", file="c.txt")
    assert score(b, a) == (100, True)     # record 70, topic 30
    assert score(c, a) == (-20, False)    # topic 30, different number -50
    assert score(b, c, a) == (100, True)  # one shared number is enough; the other is not held against it


def test_record_number_alone_is_enough():
    a = doc("x", "see NP-88213", file="a.txt")
    assert score(doc("y", "NP-88213 again", file="b.txt"), a) == (70, True)


def test_secondary_anchors_do_not_count():
    """The overtime check lists every visit Maria worked; a note about one visit is not about her overtime."""
    assert score(doc("Ask about V1001", "V1001", file="a.txt"), FACTS["overtime"]) == (0, False)


def test_two_people_in_common():
    a = doc("Shift swap", "Aisha Noor and Tom Becker swap a shift", file="a.txt")
    b = doc("Shift swap", "Tom Becker covers the shift for Aisha Noor", file="b.txt")
    assert score(b, a) == (90, True)  # person 50, two people 10, topic 30


def test_checks_join_only_within_a_family():
    expired = FACTS["worked_with_expired_credential"]
    ending = {**expired, "kind": "credential_expiring", "fact_id": "other"}
    assert match_score(ending, [expired])["attach"] is True
    tb = {**ending, "topics": ["cpr"], "anchors": [{"type": "Certification", "key": "TB test", "how": "named"}, *expired["anchors"][:1]]}
    assert match_score(tb, [expired])["attach"] is False
    ben = {**FACTS["overtime"], "topics": ["cpr"], "anchors": expired["anchors"]}
    assert match_score(ben, [expired])["attach"] is False
    assert match_score(FACTS["authorization_ending"], [PLAN])["attach"] is True  # a check may join a letter's story


def test_empty_story():
    assert match_score(CALL, []) == {"score": 0, "attach": False, "reasons": []}


def check_like(kind, **changes):
    return {**FACTS[kind], "fact_id": "other", **changes}


def named(*pairs):
    return [{"type": t, "key": k, "how": "named"} for t, k in pairs]


def test_two_bad_claims_for_one_client_stay_apart():
    """Same check, same client, same week, but another claim: the score decides."""
    first = FACTS["billed_more_than_worked"]
    second = check_like("billed_more_than_worked", anchors=named(("Claim", "CLM-2612-099"), ("Client", "Harold Voss")))
    assert score(second, first) == (40, False)  # 50 + 30 + 10 - 50


def test_expired_cpr_and_expired_tb_stay_apart():
    cpr = FACTS["worked_with_expired_credential"]
    tb = check_like("worked_with_expired_credential", topics=["cpr"], anchors=named(("Employee", "Ben Carter"), ("Certification", "TB test")))
    assert score(tb, cpr)[1] is False
    assert score(check_like("credential_expiring", topics=["cpr"], anchors=cpr["anchors"]), tb, cpr)[1] is True  # any one match will do


def test_the_same_check_must_share_the_person():
    """One check in the story has the family, another has the person: that is not a match."""
    other = check_like("overtime", anchors=named(("Employee", "Tom Becker")))
    maria = {**FACTS["overlapping_shifts"], "anchors": FACTS["overtime"]["anchors"], "topics": ["overtime"]}
    assert score(FACTS["overtime"], other, maria)[1] is False


def test_reasons_are_true_and_name_names():
    def whys(fact, *story):
        return " ".join(r["why"] for r in match_score(fact, list(story))["reasons"])
    assert "Walter Brandt" in whys(CALL, FACTS["billed_without_visit"])
    assert "NP-88213" in whys(doc("y", "NP-88213 again", file="b.txt"), doc("x", "see NP-88213", file="a.txt"))
    a, b = doc("Call Aisha Noor", "Aisha Noor"), doc("Call Tom Becker", "Tom Becker")  # one email, two people
    assert "person" not in whys(a, b).lower() and "2026-12-09_04.eml" in whys(a, b)
