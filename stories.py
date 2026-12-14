"""The CPR story, kept in state.json. Plain code, no model.

One story per caregiver whose CPR check has failed. It stays when the problem goes away, so the page can say why.
STORIES.md has the full design; the database and the other story types come later.
"""
from story_rules import check_fact, renewed, story_state

CREDENTIAL = "CPR"


def _event(story, on, what, why="", file=None, history=False):
    """history=True: read out of the records, not something that changed while Clearview was watching."""
    story["events"].append({"on": on, "what": what, "why": why, "file": file, "history": history})


def _open_story(sid, fact, finding, today):
    name = next(a["key"] for a in fact["anchors"] if a["type"] == "Employee")
    story = {"id": sid, "title": f"{name}: {CREDENTIAL} certificate", "person": name, "state": "New", "why": "", "facts": [],
             "events": [], "finding": finding, "opened": today, "updated": today, "resolved_on": None}
    if fact["due"] <= today:
        _event(story, fact["due"], f"{CREDENTIAL} certificate expired", "Date in the credentials export", fact["files"][0], True)
    for r in fact["rows"]:
        if r["export"] == "visits":
            v = r["row"]
            _event(story, v["date"], f"Worked a visit with {v['client_name']}", f"Visit {r['key']}, after the expiry date", r["file"], True)
    story["events"].sort(key=lambda e: e["on"])
    return story


def sync(stories, findings, sources, rows, today):
    """Bring the saved stories up to date with the latest check results. Changes `stories` in place.

    sources: {export: file or None}. rows: {export: [row]}. Call this only when the checks finished without an error:
    a failed check is not a fixed problem.
    """
    exports = {file: export for export, file in sources.items() if file}
    day, seen = today.isoformat(), set()
    for finding in findings:
        if finding["keys"].get("credential") != CREDENTIAL:
            continue
        fact = check_fact(finding, exports)
        sid = "cpr-" + finding["keys"]["caregiver_id"]
        story = stories.get(sid) or stories.setdefault(sid, _open_story(sid, fact, finding, day))
        seen.add((sid, fact["fact_id"]))
        old = next((f for f in story["facts"] if f["fact_id"] == fact["fact_id"]), None)
        if old is None:
            story["facts"].append({**fact, "status": "open", "proof": None, "note": ""})
            _event(story, day, "Flagged by the credential check", fact["detail"], fact["files"][0])
        elif old["status"] != "open":
            _event(story, day, "Flagged again by the credential check", fact["detail"], fact["files"][0])
        if old is not None:
            old.update(fact, status="open", proof=None, note="")
        story["finding"] = finding
    for story in stories.values():
        for fact in story["facts"]:
            if (story["id"], fact["fact_id"]) in seen or fact["status"] == "fixed":
                continue
            got = renewed(fact, rows, today)
            if got["status"] == "unknown" or (got["status"] == fact["status"] and got["why"] == fact["note"]):
                continue  # the export is missing, or nothing new to say
            file = sources.get("creds")
            fact.update(status=got["status"], note=got["why"], proof={"file": file, "row": got["row"]} if got["row"] else None)
            _event(story, day, "New certificate date found" if got["status"] == "fixed" else "No longer flagged, but no proof of a renewal",
                   got["why"], file)
        now = story_state(story["facts"], [], today, resolved_on=story["resolved_on"])
        # the rule's own words are general; a lost or fixed certificate has a more exact reason
        exact = next((f["note"] for f in reversed(story["facts"]) if f["note"]), "")
        why = exact if exact and now["state"] in ("Resolved", "Archived", "Awaiting Review") else story["finding"]["detail"]
        if now["state"] != story["state"]:
            _event(story, day, f"{story['state']} → {now['state']}", why)
            story["updated"] = day
            story["resolved_on"] = (story["resolved_on"] or day) if now["state"] in ("Resolved", "Archived") else None
        story.update(state=now["state"], why=why)
    return stories
