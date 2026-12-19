"""Rules for operational stories (STORIES.md). Plain code: no model, no database, no file reading."""
import hashlib
import json
import re
from datetime import date, timedelta

# ---- facts: who and what a record is about ---------------------------------------------

WORD = re.compile(r"[a-z0-9$.,]+")


def norm(s):
    return " ".join(WORD.findall(str(s or "").lower()))


def known_people(rows):
    """{"Employee": {full name: id}, "Client": {full name: id}} from the exports' rows."""
    out = {"Employee": {}, "Client": {}}
    places = [("creds", "Employee", "name", "caregiver_id"), ("visits", "Employee", "caregiver_name", "caregiver_id"),
              ("visits", "Client", "client_name", "client_id"), ("claims", "Client", "client_name", "client_id"),
              ("auths", "Client", "client_name", "client_id")]
    for export, role, name_col, id_col in places:
        for r in rows.get(export) or []:
            name = str(r.get(name_col) or "").strip()
            if name:
                out[role][name] = out[role].get(name) or (str(r[id_col]) if r.get(id_col) else None)
    return out


TOPICS = {
    "cpr": r"cpr",
    "tb test": r"tb test|tuberculosis",
    "background study": r"background study",
    "authorization": r"authorizations?|authorized|care plan",
    "license": r"licen[sc]es?|licensing",
    "overtime": r"overtime|over 40|40 hours",
    "payroll": r"payroll|timesheets?",
    "claim": r"claims?|denied|remittance",
    "visit": r"visits?|nobody came|no one came|nobody showed|no[- ]?show|missed|charged",
    "shift": r"shifts?|coverage|uncovered|can['’]t work|cannot work|replacement",
    "invoice": r"invoices?|balance|statement",
    "order": r"orders?",
    "survey": r"survey|plan of correction|correction order",
    "referral": r"referrals?",
    "appointment": r"appointments?",
    "incident": r"incidents?",
}


def topics_in(text):
    return sorted(t for t, words in TOPICS.items() if re.search(rf"\b(?:{words})\b", text or "", re.I))


CHECK_TOPICS = {
    "billed_more_than_worked": ["claim", "visit"], "billed_without_visit": ["claim", "visit"],
    "visit_not_billed": ["claim", "visit"], "rate_mismatch": ["claim"],
    "authorization_exceeded": ["authorization"], "authorization_ending": ["authorization"],
    "overlapping_shifts": ["shift"], "overtime": ["overtime"],
    "duplicate_vendor_invoice": ["invoice"], "invoice_quantity_mismatch": ["invoice", "order"],
}
CREDENTIAL_CHECKS = {"worked_with_expired_credential", "credential_expiring"}

RECORDS = {"Claim": r"CLM-\d+(?:-\d+)?", "Invoice": r"(?:INV|NP)-\d+", "Order": r"PO-\d+", "Visit": r"V\d{4,}"}


def _unique(anchors):
    """One anchor per (type, key); the first one wins."""
    out = {}
    for a in anchors:
        out.setdefault((a["type"], a["key"]), a)
    return list(out.values())


def anchors_in(text, people, how="named"):
    """Record numbers and known people mentioned in the text."""
    text = text or ""
    out = [{"type": t, "key": m.group(0).upper(), "how": how}
           for t, rx in RECORDS.items() for m in re.finditer(rf"\b{rx}\b", text, re.I)]
    everyone = [(role, name, pid) for role, names in people.items() for name, pid in names.items()]
    for role, name, pid in everyone:
        if re.search(rf"\b{re.escape(name)}\b", text, re.I) or (pid and re.search(rf"\b{re.escape(pid)}\b", text)):
            out.append({"type": role, "key": name, "how": how})
    found = {(a["type"], a["key"]) for a in out}
    firsts = [name.split()[0] for _, name, _ in everyone]
    for role, name, _ in everyone:
        first = name.split()[0]
        # "Maria Ortiz" is someone else, so a capitalised word straight after the first name rules it out
        if (role, name) not in found and firsts.count(first) == 1 and re.search(rf"\b{re.escape(first)}\b(?![ \t]+[A-Z])", text):
            out.append({"type": role, "key": name, "how": "first name"})
    return _unique(out)


# ---- building facts --------------------------------------------------------------------

MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)")
DURATION = re.compile(r"\b(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)\b", re.I)
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def _id(*parts):
    return hashlib.sha1(" ".join(parts).encode()).hexdigest()[:12]


def _amounts(text):
    return [float(m.group(1).replace(",", "")) for m in MONEY.finditer(text)]


def credential_column(credential):
    return credential.lower().replace(" ", "_") + "_expires"


def _check_anchors(kind, keys, rows):
    employees = [r.get("caregiver_name") or r.get("name") for r in rows]
    clients = [r.get("client_name") for r in rows]
    people = [("Employee", n) for n in employees if n] + [("Client", n) for n in clients if n]
    if kind in CREDENTIAL_CHECKS:
        main = [p for p in people if p[0] == "Employee"][:1] + [("Certification", keys["credential"])]
    elif kind in ("overtime", "overlapping_shifts"):
        main = [p for p in people if p[0] == "Employee"][:1]
    elif kind in ("duplicate_vendor_invoice", "invoice_quantity_mismatch"):
        main = [("Invoice", keys["invoice_number"])]
    else:
        record = [("Visit", keys["visit_id"])] if kind == "visit_not_billed" else [("Claim", keys["claim_id"])] if "claim_id" in keys else []
        main = record + [p for p in people if p[0] == "Client"][:1]
    columns = {"claim_id": "Claim", "visit_id": "Visit", "po_number": "Order", "invoice_number": "Invoice"}
    rest = [(t, str(r[c])) for r in rows for c, t in columns.items() if r.get(c)] + people
    return _unique([{"type": t, "key": k, "how": "named"} for t, k in main] + [{"type": t, "key": k, "how": "also"} for t, k in rest])


def _check_measures(kind, keys, rows):
    """The two numbers a check compared, each labelled with its record."""
    out = []
    for e in rows:
        r = e["row"]
        if kind == "billed_more_than_worked" and "units" in r:
            out.append(("duration", int(r["units"]) * 15, f"Claim {e['key']} bills {int(r['units']) * 15} minutes"))
        elif kind == "billed_more_than_worked":
            out.append(("duration", int(r["minutes"]), f"Visit {e['key']} lasted {int(r['minutes'])} minutes"))
        elif kind == "rate_mismatch" and "rate" in r:
            out.append(("amount", float(r["rate"]), f"Claim {e['key']} bills at ${float(r['rate']):.2f} a unit"))
        elif kind == "rate_mismatch":
            out.append(("amount", float(r["rate_per_unit"]), f"Contract rate is ${float(r['rate_per_unit']):.2f} a unit"))
        elif kind == "invoice_quantity_mismatch":
            what = f"Invoice {e['key']} bills" if r.get("invoice_number") else f"Order {e['key']} asked for"
            out.append(("amount", int(r["qty"]), f"{what} {r['qty']}"))
    return [{"what": w, "value": v, "label": label} for w, v, label in out]


def check_fact(finding, exports):
    """A fact from an audit finding. exports: {file: export name}."""
    kind, keys, evidence = finding["type"], finding["keys"], finding["evidence"]
    rows = [e["row"] for e in evidence]
    due = None
    if kind in CREDENTIAL_CHECKS:
        due = str(rows[0][credential_column(keys["credential"])])
    elif kind == "authorization_ending":
        due = str(rows[0]["end_date"])
    dates = {str(r[c]) for r in rows for c in ("date", "received_date", "order_date") if r.get(c)} | ({due} if due else set())
    stable = {k: v for k, v in keys.items() if k != "hours"}  # the total changes every week; the problem is the same
    return {
        "fact_id": _id(kind, json.dumps(stable, sort_keys=True, default=str)), "origin": "check", "kind": kind,
        "claim": finding["title"], "detail": finding["detail"], "effect": "concern", "severity": finding["severity"],
        "money": finding["money_at_risk"], "due": due, "dates": sorted(dates),
        "files": list(dict.fromkeys(e["file"] for e in evidence)),
        "rows": [{"export": exports.get(e["file"]), **e} for e in evidence], "quote": "", "context": None,
        "confidence": 1.0, "flagged": False, "anchors": _check_anchors(kind, keys, rows),
        "topics": [keys["credential"].lower()] if kind in CREDENTIAL_CHECKS else CHECK_TOPICS[kind], "topics_from": "own",
        "measures": _check_measures(kind, keys, evidence),
    }


def document_fact(item, file, text, context, people, flagged):
    """A fact from something the model copied out of a letter, email or note."""
    quote, due = item.get("evidence") or "", item.get("due")
    due = due.isoformat() if isinstance(due, date) else due
    own = f"{item['title']}\n{quote}"
    anchors = anchors_in(own, people)
    if not any(a["type"] in people for a in anchors):
        anchors += [{**a, "how": "document"} for a in anchors_in(text, people) if a["type"] in people]
    topics = topics_in(own)
    return {
        "fact_id": _id(file, item["kind"], norm(quote)), "origin": "document", "kind": item["kind"],
        "claim": item["title"], "detail": item.get("done_note") or "",
        "effect": "resolves" if item.get("status") == "done" else "concern", "severity": None,
        "money": next(iter(_amounts(quote)), None), "due": due, "dates": sorted({*ISO.findall(file), *([due] if due else [])}),
        "files": [file], "rows": [], "quote": quote, "context": context,
        "confidence": {"exact": 0.95, "close": 0.7}.get(context["match"], 0.2), "flagged": bool(flagged), "anchors": anchors,
        "topics": topics or topics_in(text), "topics_from": "own" if topics else "document",
        "measures": [{"what": "duration", "value": float(m.group(1)) * (60 if m.group(2).lower().startswith("h") else 1),
                      "label": m.group(0)} for m in DURATION.finditer(quote)]
                    + [{"what": "amount", "value": v, "label": f"${v:,.2f}"} for v in _amounts(quote)],
    }


def renewed(fact, rows, today):
    """Did the current exports prove that an expired credential or ending authorization was renewed?"""
    kind = fact["kind"]

    if kind in CREDENTIAL_CHECKS:
        credential_key = next((a["key"] for a in fact["anchors"] if a["type"] == "Certification"), None)
        rows_list = rows.get("creds")

        if not rows_list:
            return {"status": "unknown", "why": "The credentials export is missing or empty.", "row": None}

        anchor_row = fact["rows"][0]["row"]
        target_id = anchor_row.get("caregiver_id")
        matching_row = None
        for r in rows_list:
            if r.get("caregiver_id") == target_id:
                matching_row = r
                break

        if matching_row is None:
            return {"status": "lost", "why": f"No current record found for caregiver {target_id}.", "row": None}

        col = credential_column(credential_key)
        if col not in matching_row:
            return {"status": "lost", "why": f"The new date column for {credential_key} is missing.", "row": matching_row}
        new_date_str = matching_row[col]

    else:
        rows_list = rows.get("auths")

        if not rows_list:
            return {"status": "unknown", "why": "The authorizations export is missing or empty.", "row": None}

        anchor_row = fact["rows"][0]["row"]
        target_id = anchor_row.get("client_id")
        target_service = anchor_row.get("service_code")
        matching_row = None
        for r in rows_list:
            if r.get("client_id") == target_id and r.get("service_code") == target_service:
                matching_row = r
                break

        if matching_row is None:
            return {"status": "lost", "why": "No current authorization found for this client and service.", "row": None}

        new_date_str = matching_row.get("end_date")

    try:
        new_date = date.fromisoformat(str(new_date_str))
    except ValueError:  # blank, words, or a day that doesn't exist
        return {"status": "lost", "why": f"The record was due on {fact['due']} and its new date can't be read.", "row": matching_row}
    due = date.fromisoformat(fact["due"])

    if new_date > due and new_date >= today:
        if kind in CREDENTIAL_CHECKS:
            why = f"{credential_key} was renewed: old date {fact['due']}, new date {new_date.isoformat()}."
        else:
            why = f"Authorization renewed: old date {fact['due']}, new end date {new_date.isoformat()}."
        return {"status": "fixed", "why": why, "row": matching_row}

    what = credential_key if kind in CREDENTIAL_CHECKS else "Authorization"
    why = (f"{what} has a new date, {new_date_str}, but that has already passed." if new_date > due
           else f"{what} date is still {new_date_str}. No renewal found.")
    return {"status": "lost", "why": why, "row": matching_row}


def story_state(facts, conflicts, today, owner=None, resolved_on=None):
    """Determine the state of an operational story (STORIES.md section 5). First match wins."""

    open_checks = [f for f in facts if f.get("origin") == "check" and f.get("status") == "open"]
    open_concerns = [
        f for f in facts
        if f.get("origin") == "document" and f.get("effect") == "concern" and f.get("status") == "open"
    ]

    state = None
    why = ""

    # Rule 1: owner actions
    if owner == "resolve":
        state, why = "Resolved", "Owner resolved the story."
    elif owner == "dismiss":
        state, why = "Archived", "Owner dismissed the story."

    # Rule 2: external conflicts
    if state is None and conflicts:
        state, why = "Awaiting Review", "Conflicts need to be resolved first."

    # Rule 3: resolving document + open check
    if state is None:
        has_resolves = any(f.get("effect") == "resolves" for f in facts)
        if has_resolves and open_checks:
            state, why = "Awaiting Review", "A resolution document is pending alongside open checks."

    # Rule 4: open checks by severity
    if state is None:
        high_or_medium = [f for f in open_checks if f.get("severity") in ("high", "medium")]
        if high_or_medium:
            state, why = "Needs Attention", "High or medium severity checks are still open."
        elif open_checks and not open_concerns:
            state, why = "Monitoring", "Only low severity checks are open."

    # Rule 5: risky open concerns
    if state is None:
        risky = [f for f in open_concerns if f.get("flagged") or f.get("confidence", 1.0) < 0.5]
        if risky:
            state, why = "Awaiting Review", "Some concerns are flagged or have low confidence."

    # Rule 6: open concerns with due dates
    if state is None and open_concerns:
        cutoff = today + timedelta(days=14)
        has_urgent = any(f.get("due") and date.fromisoformat(f["due"]) <= cutoff for f in open_concerns)
        if has_urgent:
            state, why = "Needs Attention", "Open concerns have approaching or overdue due dates."
        elif any(f.get("due") for f in open_concerns):
            state, why = "Monitoring", "Open concerns have future due dates."
        elif all(f.get("kind") == "event" for f in open_concerns):
            state, why = "Monitoring", "Open concerns are all events without due dates."
        else:
            state, why = "Needs Attention", "Open concerns lack due dates but aren't events."

    # Rule 7: lost facts
    if state is None and any(f.get("status") == "lost" for f in facts):
        state, why = "Awaiting Review", "Some facts have been marked as lost."

    # Rule 8: resolved or archived
    if state is None:
        if resolved_on:
            resolved_date = date.fromisoformat(resolved_on)
            if today - resolved_date > timedelta(days=30):
                state, why = "Archived", "The story was resolved more than 30 days ago."
            else:
                state, why = "Resolved", "All items in the story are resolved."
        else:
            state, why = "Resolved", "All items in the story are resolved."

    # Last step: confirm override
    if owner == "confirm" and state in ("Needs Attention", "Awaiting Review"):
        state = "Confirmed"

    return {"state": state, "why": why}


# ---- matching facts to stories -----------------------------------------------------------

PEOPLE = {"Employee", "Client", "Person"}


def _main(fact, types):
    """{(type, key): how} for the fact's main anchors. "also" anchors are only mentioned in its rows, so they never match."""
    return {(a["type"], a["key"]): a["how"] for a in fact["anchors"] if a["how"] != "also" and a["type"] in types}


def _same_family(a, b):
    """Two checks about one thing: the same rule or both credential rules, for the same credential, and the same person or record."""
    family = a["kind"] == b["kind"] or {a["kind"], b["kind"]} <= CREDENTIAL_CHECKS
    subject = PEOPLE | set(RECORDS)
    return (family and _main(a, {"Certification"}).keys() == _main(b, {"Certification"}).keys()
            and bool(_main(a, subject).keys() & _main(b, subject).keys()))


def match_score(fact, story_facts):
    """Does this fact belong to the story? Points, and the reason for each. STORIES.md section 4."""
    reasons = []

    def add(points, why):
        reasons.append({"points": points, "why": why})

    def names(keys):
        return ", ".join(sorted(key for _, key in keys))

    mine, theirs = _main(fact, RECORDS), [k for f in story_facts for k in _main(f, RECORDS)]
    records = mine.keys() & set(theirs)
    if records:
        add(70, f"Same record number: {names(records)}")
    elif {t for t, _ in mine} & {t for t, _ in theirs}:
        add(-50, "A different record number of the same type")

    me = _main(fact, PEOPLE)
    them = [(k, how) for f in story_facts for k, how in _main(f, PEOPLE).items()]
    people = me.keys() & {k for k, _ in them}
    sure = {k for k in people if me[k] == "named" and (k, "named") in them}
    papers = {n for n in fact["files"] if n.lower().endswith((".eml", ".pdf", ".docx"))} & {n for f in story_facts for n in f["files"]}
    if sure:
        add(50, f"Same person: {names(sure)}")
    elif people:
        add(40, f"Probably the same person: {names(people)}")
    elif papers:
        add(40, f"Same letter or email: {', '.join(sorted(papers))}")
    if len(people) > 1:
        add(10, f"Several people in common: {names(people)}")

    on_topic = [f for f in story_facts if set(f["topics"]) & set(fact["topics"])]
    if on_topic:
        own = fact["topics_from"] == "own" and any(f["topics_from"] == "own" for f in on_topic)
        shared = sorted({t for f in on_topic for t in f["topics"]} & set(fact["topics"]))
        add(30 if own else 25, f"Same subject: {', '.join(shared)}")

    days = [abs((date.fromisoformat(a) - date.fromisoformat(b)).days) for a in fact["dates"] for f in story_facts for b in f["dates"]]
    if days and min(days) <= 7:
        add(10, "Dates within 7 days")
    places = _main(fact, {"Location"}).keys() & {k for f in story_facts for k in _main(f, {"Location"})}
    if places:
        add(10, f"Same address: {names(places)}")

    score = sum(r["points"] for r in reasons)
    attach = score >= 70 and bool(records or on_topic)
    checks = [f for f in story_facts if f["origin"] == "check"]
    if fact["origin"] == "check" and checks:
        attach = attach and any(_same_family(fact, f) for f in checks)
    return {"score": score, "attach": attach, "reasons": reasons}


def conflicts(facts):
    """Records in one story that disagree. Both sides are shown; code never picks a winner. STORIES.md section 6."""
    out, live = [], [f for f in facts if f.get("status") != "fixed"]

    def clash(a, file_a, b, file_b):
        out.append({"why": f"The records disagree: {a['label']}, but {b['label']}.",
                    "sides": [{"label": a["label"], "file": file_a}, {"label": b["label"], "file": file_b}]})

    for f in live:
        m = f["measures"]
        if f["origin"] == "check" and len(m) == 2 and m[0]["value"] != m[1]["value"]:
            clash(m[0], f["rows"][0]["file"], m[1], f["rows"][1]["file"])
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if a["files"][0] == b["files"][0]:
                continue
            for what in ("duration", "amount"):
                # an amount in a letter only compares with another letter's amount for the same record
                if what == "amount" and not (a["origin"] == b["origin"] == "document"
                                             and _main(a, RECORDS).keys() & _main(b, RECORDS).keys()):
                    continue
                mine, theirs = ([m for m in f["measures"] if m["what"] == what] for f in (a, b))
                if mine and theirs and not {m["value"] for m in mine} & {m["value"] for m in theirs}:
                    clash(mine[0], a["files"][0], theirs[0], b["files"][0])
    return out


_EXPORT_COL = {
    "claims": "claim_id", "visits": "visit_id", "auths": "client_id",
    "pos": "po_number", "invoices": "invoice_number", "creds": "caregiver_id",
}


def check_fixed(fact, rows, today):
    """Is there proof the problem was fixed? STORIES.md section 7.

    Call this only when the checks ran without an error and no longer report this problem; it doesn't run the check again.
    """
    if fact["kind"] in CREDENTIAL_CHECKS or fact["kind"] == "authorization_ending":
        r = renewed(fact, rows, today)
        row = r.get("row")
        return {"status": r["status"], "why": r["why"], "rows": [row] if row else []}
    needed = set(r["export"] for r in fact["rows"])
    if fact["kind"] == "billed_without_visit":
        needed.add("visits")
    if fact["kind"] == "visit_not_billed":
        needed.add("claims")
    for e in needed:
        if not rows.get(e):
            return {"status": "unknown", "why": f"The {e} export is missing or empty.", "rows": []}
    def _key(exp):
        c = _EXPORT_COL.get(exp)
        if c:
            return lambda r: r.get(c)
        if exp == "rates":
            return lambda r: r.get("payer", "") + "/" + r.get("service_code", "")
    found, missing = [], []
    for fr in fact["rows"]:
        exp, target = fr["export"], fr["key"]
        kf = _key(exp)
        match = next((c for c in rows[exp] if kf(c) == target), None)
        if match is not None:
            found.append(match)
        else:
            missing.append(target)
    if missing:
        why = "No longer in the exports: " + ", ".join(str(m) for m in missing) + ". A person should check."
        return {"status": "lost", "why": why, "rows": found}
    return {"status": "fixed", "why": "The same records are still in the exports, and the check no longer finds a problem.", "rows": found}
