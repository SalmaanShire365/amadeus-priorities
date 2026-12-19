<!-- title: Owner actions on stories: confirm, resolve, dismiss, reopen -->
<!-- files: stories.py engine.py tests/test_story_actions.py STORIES.md -->
<!-- test: python3 -m pytest tests/test_story_actions.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "Files". Don't touch audits.py, story_rules.py or any labels.json unless they are listed.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named under "Test" and fix your code until it passes. Never edit a test's expected values to make it pass.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.

## Task
1. stories.py: `act(story, action, note, today)` returns an error string or None.
   - action must be confirm, resolve, dismiss or reopen. resolve and dismiss need a non-blank note.
   - reopen: story["owner"] = None. Others: story["owner"] = {"action", "note", "at": today ISO,
     "facts": sorted fact_ids whose status is "open"}.
   - Add an event "You <confirmed|resolved|dismissed|reopened> this" with the note as why, then call settle().
2. settle(): pass owner=story["owner"]["action"] (or None) to story_state(). When the owner resolved or dismissed it,
   why = "You resolved this: <note>" / "You dismissed this: <note>".
3. sync(): when a NEW fact joins an existing story whose owner action is resolve or dismiss, add the event
   "New record after you <resolved|dismissed> it" (why: "Clearview put it back for you to look at.") and set owner = None.
4. engine.py: `apply_action(req)` returns (status, body):
   - 400 if req isn't a dict, id/action aren't strings, note isn't a string or None, the id isn't a story, or act() returns
     an error ({"error": ...}).
   - Otherwise 200 {"id", "state", "why"}. Hold `lock` while changing the story, then call save_state() after releasing it.
   - In do_POST, route "/api/action": parse JSON (bad JSON → 400 {"error": "not JSON"}), then reply with apply_action().
5. STORIES.md section 0: owner actions are built.

## Test: tests/test_story_actions.py (no model)
Same fixture as tests/test_stories_all.py.
- resolve with no note → 400; action "pay" → 400; unknown id → 400; a list instead of a dict → 400.
- resolve the duplicate-vendor-invoice story with a note → 200 and "Resolved". Load engine.STATE from disk, put its
  stories back into engine.state (a restart), run_audits(): still "Resolved" and why contains the note. reopen → "Needs Attention".
- confirm the visit-not-billed story → "Confirmed".
- dismiss "cpr-C06" with a note → "Archived"; run_audits() again → still "Archived". Then save a copy of
  samples/larkspur-home-care/demo/caregiver_credentials_2026-12-14.xlsx into tmp_path/hr with C06's cpr_expires set to
  "2026-12-28" (openpyxl): run_audits() → owner is None, state "Needs Attention", and an event
  "New record after you dismissed it" exists.
