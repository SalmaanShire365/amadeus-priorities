"""Link an audit finding to the letters and emails that mention it. Plain code, no model."""
import re

WORDS = {
    "billed_without_visit": r"nobody came|no one came|no.?show|missed|charged?|billed",
    "billed_more_than_worked": r"billed|charged|left early|hours",
    "visit_not_billed": r"not billed|unbilled|missing claim",
    "authorization_exceeded": r"authorized|authorization|units",
    "authorization_ending": r"authorization|renewal|care plan",
    "rate_mismatch": r"rate",
    "overlapping_shifts": r"overlap\w*|double.?booked|two clients",
    "overtime": r"overtime|over 40|40 hours",
    "duplicate_vendor_invoice": r"invoice",
    "invoice_quantity_mismatch": r"invoice|order",
}
ABOUT_CAREGIVER = {"overtime", "worked_with_expired_credential", "credential_expiring"}


def related(finding, texts):
    """finding: a dict from state["findings"]. texts: {file: text}, letters and emails only.
    Returns [{"file", "words", "why"}]; words is the matched text, so the page can locate() it."""
    keys, rows = finding["keys"], [e["row"] for e in finding["evidence"]]
    fields = ["caregiver_name", "name"] if finding["type"] in ABOUT_CAREGIVER else ["client_name", "caregiver_name", "name"]
    names = {str(r[f]) for r in rows for f in fields if r.get(f)}
    ids = {str(keys[k]) for k in ("claim_id", "visit_id", "invoice_number", "po_number") if keys.get(k)}
    credential = keys.get("credential")
    topic = re.escape(credential) if credential else WORDS.get(finding["type"])
    out = []
    for file, text in sorted(texts.items()):
        find = lambda pattern: re.search(rf"\b(?:{pattern})\b", text, re.I)
        about = find(topic) if topic else None
        hit = next((m for m in (find(re.escape(i)) for i in ids) if m), None)
        why = "mentions the same record number"
        if not hit and about:
            hit = next((m for m in (find(re.escape(n)) for n in names) if m), None)
            why = "mentions the same person and topic"
            if not hit and any(find(re.escape(n.split()[0])) for n in names):
                hit, why = about, "mentions the first name and topic"
            if not hit and finding["type"] == "worked_with_expired_credential":
                hit, why = about, f"mentions {credential}"
        if hit:
            out.append({"file": file, "words": hit.group(0), "why": why})
    return out
