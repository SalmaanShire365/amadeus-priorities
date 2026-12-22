<!-- title: Export the Larkspur demo as a static snapshot -->
<!-- files: engine.py export_demo.py .gitignore tests/test_export_demo.py -->
<!-- test: python3 -m pytest tests/test_export_demo.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
`python3 export_demo.py` turns a finished Larkspur run into files a static host can serve. Visitors need no Python or model.

1. engine.py: move the dict built in do_GET for /api/state into `state_view()` and call it there. No behaviour change.
2. export_demo.py, `build(view, watched, out)`:
   - First check safety, and raise ValueError on any failure: the set of relative paths AND sha256 of every file in `watched` equal
     those in samples/larkspur-home-care/watched. This guarantees that no real client file can ever be published.
   - Then check quality, and raise ValueError: 12 findings, audit_error empty, 8 emails with a category and no "error", at least 5 items
     of kind "deadline", and no file with hash None.
   - Write out/state.json from the view, without log, roots, watched, audit_error and each file's failed_hash/retry_at/errors. Set
     roots to [], watched to "" and actions to {}.
   - Copy each watched file to out/files/<same relative path>.
   - Copy index.html to out/index.html, inserting `<script>window.CLEARVIEW_DEMO = true;</script>` just before the first `<script>`.
   - Last, search every text file written for the home folder path, "100.", ".ts.net" used as a host name, and "/api/". Raise if the first
     three appear in state.json. ("/api/" may stay in index.html.)
3. export_demo.py main: `--out` (default demo-site). Put "--demo larkspur" in sys.argv before importing engine, run engine.scan_once() until every
   file has a hash or 20 minutes pass, call build(), print what was written. Build into a temp folder and swap it in only on success, so
   a failed run leaves the old site alone.
4. demo-site/ is committed on purpose: make sure .gitignore doesn't exclude it.

## Test: tests/test_export_demo.py (no model)
Make a passing view by hand in the test (12 findings, 8 emails, 5 deadlines) and use a temp copy of the sample folder.
- build() writes state.json, index.html with the flag, and all sample files.
- One extra file in watched -> ValueError and nothing written. One changed byte -> ValueError.
- 11 findings -> ValueError. An email with an error -> ValueError.
- The output has no "log", and watched is "".
