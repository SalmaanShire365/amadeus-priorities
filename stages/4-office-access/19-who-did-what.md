<!-- title: Record who resolved, dismissed or changed anything -->
<!-- files: engine.py stories.py handled.py activity.py backup.py index.html tests/test_activity.py -->
<!-- test: python3 -m pytest tests/test_activity.py tests/test_story_actions.py tests/test_handled.py tests/test_backup.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
Each owner or staff action is on record with a name and a time, and the record can't be quietly edited.

1. activity.py: append one JSON line per event to DATA/activity.jsonl (mode 0600; lock, flush and fsync): at (UTC, ISO), local date, user, action, kind (story, item, settings,
   folder, upload, login, logout, login_failed), id, title, note, from, to, and prev: the sha256 of the line before. `verify()` returns the first line that doesn't
   match, or None. The user is "this computer" when AUTH is off. Never record a password, token or settings secret.
2. Record in the server, using the session's user. Never accept a name from the request. Write the line first: if it can't be written, the action fails with
   500 and nothing changes.
3. stories.act() and handled.mark() take an optional `by`, saved with the action; story events say "Dana dismissed this" rather than "You dismissed this" when it is
   given. Without it, the wording and existing tests stay the same.
4. index.html, "Activity & exports": a table of the newest 200 events (GET /api/activity, owner only), a warning if verify() finds a problem, and a CSV
   export of the whole record. Reuse the page's existing protection against spreadsheet formulas.
5. backup.py: include activity.jsonl, and check that each line is valid JSON.

## Test: tests/test_activity.py
- Resolve, dismiss, reopen, item done, a failed login and a settings change each add one line with the right user.
- A "user" sent in the request body is ignored.
- Changing or deleting a middle line makes verify() point to it.
- When the file can't be written, the action returns 500 and the story is unchanged.
