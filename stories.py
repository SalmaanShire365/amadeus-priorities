"""Stories, kept in state.json. Plain code, no model.

Every audit finding becomes or joins a story. A story stays when the problem goes away, so the page can say why,
and it closes only with proof. STORIES.md has the full design; the database and owner actions come later.
"""
from story_rules import CREDENTIAL_CHECKS, check_fact, check_fixed, conflicts, match_score, story_state

CHECK_NAMES = {
    "billed_more_than_worked": "the billing check", "billed_without_visit": "the billing check",
    "visit_not_billed": "the billing check", "rate_mismatch": "the contract rate check",
    "authorization_exceeded": "the authorization check", "authorization_ending": "the authorization check",
    "overlapping_shifts": "the schedule check", "overtime": "the overtime check",
    "worked_with_expired_credential": "the credential check", "credential_expiring": "the credential check",
    "duplicate_vendor_invoice": "the purchasing check", "invoice_quantity_mismatch": "the purchasing check",
}


def _event(story, on, what, why="", file=None, history=False):
    """history=True: read out of the records, not something that changed while Clearview was watching."""
    story["events"].append({"on": on, "what": what, "why": why, "file": file, "history": history})


def _anchor(fact, *types):
    return next((a["key"] for a in fact["anchors"] if a["type"] in types), None)


def _open_story(sid, title, person, fact, finding, today):
    story = {"id": sid, "title": title, "person": person, "kind": finding["type"], "severity": finding["severity"],
             "money": finding["money_at_risk"], "state": "New", "why": "", "facts": [], "events": [], "finding": finding,
             "opened": today, "updated": today, "resolved_on": None, "owner": None, "conflicts": []}
    if finding["type"] in CREDENTIAL_CHECKS:
        credential = finding["keys"]["credential"]
        if fact["due"] <= today:
            _event(story, fact["due"], f"{credential} certificate expired", "Date in the credentials export", fact["files"][0], True)
        for r in fact["rows"]:
            if r["export"] == "visits":
                v = r["row"]
                _event(story, v["date"], f"Worked a visit with {v['client_name']}", f"Visit {r['key']}, after the expiry date", r["file"], True)
        story["events"].sort(key=lambda e: e["on"])
    return story


def _place(stories, fact, finding, today):
    """The story this finding belongs to, opened if needed, and the match reasons."""
    kind = finding["type"]
    if kind in CREDENTIAL_CHECKS:
        credential, cid = finding["keys"]["credential"], finding["keys"]["caregiver_id"]
        sid = "cpr-" + cid if credential == "CPR" else credential.lower().replace(" ", "-") + "-" + cid
        name = _anchor(fact, "Employee")
        title = f"{name}: CPR certificate" if credential == "CPR" else f"{name}: {credential}"
        return stories.get(sid) or stories.setdefault(sid, _open_story(sid, title, name, fact, finding, today)), []
    held = next((s for s in stories.values() if any(f["fact_id"] == fact["fact_id"] for f in s["facts"])), None)
    if held:
        return held, next(f.get("matched", []) for f in held["facts"] if f["fact_id"] == fact["fact_id"])
    scored = [(match_score(fact, s["facts"]), s) for s in stories.values() if s["kind"] not in CREDENTIAL_CHECKS]
    scored = [(m, s) for m, s in scored if m["attach"]]
    if scored:
        m, story = max(scored, key=lambda ms: ms[0]["score"])
        return story, m["reasons"]
    sid = kind.replace("_", "-") + "-" + fact["fact_id"]
    story = _open_story(sid, finding["title"], _anchor(fact, "Employee", "Client"), fact, finding, today)
    stories[sid] = story
    return story, []


def _fixed_event(kind):
    if kind in CREDENTIAL_CHECKS:
        return "New certificate date found"
    if kind == "authorization_ending":
        return "New end date found"
    return "The check passes on the same records"


def settle(story, today):
    """Work out the story's state from its facts and conflicts, and say why."""
    day = today.isoformat()
    story["conflicts"] = conflicts(story["facts"])
    owner_action = None
    why = ""
    if story.get("owner"):
        owner_action = story["owner"]["action"]
        if owner_action == "resolve":
            why = f"You resolved this: {story['owner']['note']}"
        elif owner_action == "dismiss":
            why = f"You dismissed this: {story['owner']['note']}"
    now = story_state(story["facts"], story["conflicts"], today, owner=owner_action, resolved_on=story["resolved_on"])
    exact = next((f["note"] for f in reversed(story["facts"]) if f["note"]), "")
    if now["state"] == "Awaiting Review" and story["conflicts"]:
        why = story["conflicts"][0]["why"]
    elif exact and now["state"] in ("Resolved", "Archived", "Awaiting Review"):
        why = exact
    else:
        if not owner_action:
            why = story["finding"]["detail"]
    if now["state"] != story["state"]:
        if story["state"] != "New":
            _event(story, day, f"{story['state']} → {now['state']}", why)
        story["updated"] = day
        story["resolved_on"] = (story["resolved_on"] or day) if now["state"] in ("Resolved", "Archived") else None
    story.update(state=now["state"], why=why)


def act(story, action, note, today):
    """Apply an owner action on a story. Returns an error string or None."""
    if action not in ("confirm", "resolve", "dismiss", "reopen"):
        return f"Unknown action: {action}"
    if action in ("resolve", "dismiss") and not (note and note.strip()):
        return f"{action} requires a note"
    day = today.isoformat()
    if action == "reopen":
        story["owner"] = None
    else:
        open_fact_ids = sorted(f["fact_id"] for f in story["facts"] if f.get("status") == "open")
        story["owner"] = {"action": action, "note": note, "at": day, "facts": open_fact_ids}
    what = {"confirm": "confirmed", "resolve": "resolved", "dismiss": "dismissed", "reopen": "reopened"}[action]
    _event(story, day, f"You {what} this", note or "")
    settle(story, today)
    return None


def sync(stories, findings, sources, rows, today):
    """Bring the saved stories up to date with the latest check results. Changes `stories` in place.

    sources: {export: file or None}. rows: {export: [row]}. Call this only when the checks finished without an error:
    a failed check is not a fixed problem.
    """
    exports = {file: export for export, file in sources.items() if file}
    day, seen, first = today.isoformat(), set(), not stories
    for finding in findings:
        fact = check_fact(finding, exports)
        story, matched = _place(stories, fact, finding, day)
        seen.add((story["id"], fact["fact_id"]))
        check = CHECK_NAMES[finding["type"]]
        old = next((f for f in story["facts"] if f["fact_id"] == fact["fact_id"]), None)
        if old is None:
            owner_action = story.get("owner", {}).get("action") if story.get("owner") else None
            if owner_action in ("resolve", "dismiss"):
                what = "resolved" if owner_action == "resolve" else "dismissed"
                _event(story, day, f"New record after you {what} it", "Clearview put it back for you to look at.")
                story["owner"] = None
            story["facts"].append({**fact, "status": "open", "proof": None, "note": "", "matched": matched})
            _event(story, day, f"Flagged by {check}", fact["detail"], fact["files"][0], first)
        else:
            if old["status"] != "open":
                _event(story, day, f"Flagged again by {check}", fact["detail"], fact["files"][0])
            old.update(fact, status="open", proof=None, note="")
        story["finding"] = finding
    for story in stories.values():
        for fact in story["facts"]:
            if (story["id"], fact["fact_id"]) in seen or fact["status"] == "fixed":
                continue
            got = check_fixed(fact, rows, today)
            if got["status"] == "unknown" or (got["status"] == fact["status"] and got["why"] == fact["note"]):
                continue  # the export is missing, or nothing new to say
            export = ("creds" if fact["kind"] in CREDENTIAL_CHECKS else "auths" if fact["kind"] == "authorization_ending"
                      else fact["rows"][0]["export"])
            file = sources.get(export)
            # a claim and its visit come from different exports, so each proof row names its own file
            where = [sources.get(next((fr["export"] for fr in fact["rows"] if fr["key"] in r.values()), export)) for r in got["rows"]]
            proof = {"file": file, "row": got["rows"][0], "rows": [{"file": w, "row": r} for w, r in zip(where, got["rows"])]} if got["rows"] else None
            fact.update(status=got["status"], note=got["why"], proof=proof)
            _event(story, day, _fixed_event(fact["kind"]) if got["status"] == "fixed" else "No longer flagged, but no proof of a fix",
                   got["why"], file)
        settle(story, today)
    return stories
