<!-- title: Stories for every audit finding, closed only with proof -->
<!-- files: stories.py engine.py tests/test_cpr_story.py tests/test_stories_all.py STORIES.md -->
<!-- test: python3 -m pytest tests/test_stories_all.py tests/test_cpr_story.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "Files". Don't touch audits.py, story_rules.py or any labels.json unless they are listed.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named under "Test" and fix your code until it passes. Never edit a test's expected values to make it pass.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.

## Background
stories.py turns only CPR findings into stories. story_rules.py already has the rules for every type and is tested:
check_fact(), match_score(), conflicts(), check_fixed(), story_state(). Use them; don't change story_rules.py.

## Task
1. engine.run_audits(): build `rows` for every export, not just creds:
   `rows = {k: (audits.read_xlsx if v.endswith(".xlsx") else audits.read_csv)(WATCHED / v) if v else [] for k, v in sources.items()}`
2. stories.sync(stories, findings, sources, rows, today): every finding becomes or joins a story.
   - Credential checks (worked_with_expired_credential, credential_expiring): story id "cpr-<caregiver_id>" for CPR,
     otherwise "<credential lowercased, spaces to hyphens>-<caregiver_id>" (e.g. "tb-test-C02"). Title
     "<name>: CPR certificate" for CPR, "<name>: <credential>" otherwise.
   - Any other finding: if an existing story already holds a fact with the same fact_id, use it. Else score it against
     each non-credential story with match_score(fact, story["facts"]); attach to the best one with attach=True. Else open
     a new story, id "<type with _ as ->-<fact_id>", title = the finding's title.
   - Save the match reasons on the fact as "matched" (a list of {points, why}).
   - Story fields: id, title, person, kind (finding type), severity, money (money_at_risk), state, why, facts, events,
     finding, opened, updated, resolved_on, owner (None), conflicts.
   - Keep the CPR history events exactly as now (expiry date, visits worked after it).
   - Event wording: "Flagged by <check name>", where check name is "the billing check", "the contract rate check",
     "the authorization check", "the schedule check", "the overtime check", "the credential check" or "the purchasing check".
   - First reading: if `stories` was empty when sync started, the "Flagged by…" events get history=True, so
     "What changed" doesn't list all 12 on the first run.
3. A fact that a scan no longer reports: call check_fixed(fact, rows, today) for every type (it already calls renewed()
   for credentials and authorizations). "unknown" changes nothing. Store status, note = why, and
   proof = {"file", "row", "rows": [{"file", "row"}]} when rows came back. Event: "New certificate date found" (credentials),
   "New end date found" (authorization_ending), "The check passes on the same records" (others), or
   "No longer flagged, but no proof of a fix" when lost.
4. Move the state step into `settle(story, today)`: story["conflicts"] = conflicts(story["facts"]); state from
   story_state(facts, conflicts, today, owner=None, resolved_on=...). why = the first conflict's "why" when the state is
   Awaiting Review because of conflicts; the fact's note when Resolved/Archived/Awaiting Review and a note exists;
   otherwise the finding's detail. Add the "<old> → <new>" event only when the old state wasn't "New".
5. tests/test_cpr_story.py: two changes only. `assert list(stories) == ["cpr-C06"]` becomes `assert "cpr-C06" in stories`;
   `engine.story_views()[0]` becomes the view whose id is "cpr-C06". Nothing else in that file.
6. STORIES.md section 0: say what is built now.

## Test: tests/test_stories_all.py (no model)
Fixture: copy all of samples/larkspur-home-care/watched to tmp_path; monkeypatch engine.WATCHED, engine.TODAY = 2026-12-14,
engine.STATE = tmp_path/"state.json", engine.state["stories"] = {}, engine.state["files"] = {}.
- After engine.run_audits(): 12 stories, one per finding; no event has history False; overtime story is "Monitoring";
  "cpr-C06" is "Needs Attention".
- The billed-more-than-worked story is "Awaiting Review" and its conflict sides are
  "Claim CLM-2612-010 bills 240 minutes" and "Visit V1010 lasted 180 minutes".
- Edit the claims CSV so CLM-2612-010 has units 12 (and amount 12 x rate): that story becomes "Resolved", its fact has
  proof rows, and the event "The check passes on the same records" is not history.
- Delete the CLM-2612-023 row: the billed-without-visit story becomes "Awaiting Review" and its why mentions CLM-2612-023.
- Running run_audits() twice with no change leaves stories identical (json.dumps equal).
