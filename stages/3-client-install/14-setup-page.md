<!-- title: Setup page with a connection check -->
<!-- files: engine.py setup.html index.html README.md tests/test_setup_page.py -->
<!-- test: python3 -m pytest tests/test_setup_page.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
An owner sets up Clearview at /setup instead of in a terminal.

1. engine.py, all behind local_only():
   - GET /setup serves setup.html.
   - GET /api/settings returns the current values and `locked`: the keys set by an environment variable, which the page can't change.
   - POST /api/settings calls save_settings(). Problems -> 400 {"problems": {...}}. Saved -> 200 {"restart": true}, then restart. Refuse with 400 in --demo mode.
   - GET /api/health returns a list of {name, ok, detail}: folder can be read; folder has at least one export the checks know (audits.find_sources);
     the model server answers (model_problem()); the chosen model is installed there (Ollama /api/tags, or /models); Tesseract is installed (say it is
     optional); free disk space above 5 GB. Every check has a 3-second limit and never raises.
2. Restart: `restart()` waits 0.5 s in a thread, then os.execv(sys.executable, [sys.executable] + sys.argv without "--fresh"). Take `lock` first so state.json isn't being written.
3. setup.html: plain JS, same look as index.html (read DESIGN.md section 3). Fields with plain labels: business name, folder to watch, and an "Advanced" part
   for the model settings. Next to each locked field say "Set by the installer". Problems show beside their field. "Save" and "Check connections"; checks show
   as a list of ticks and crosses with what to do. After saving, wait for the server to return, then run the checks.
4. index.html: a "Setup" link in the sidebar, hidden when DEMO. With no business set and no files, show "Finish setup" linking to /setup.

## Test: tests/test_setup_page.py (no model; replace restart() with a stub)
- GET /setup is 200. Another Host or Origin gets 403 on all three API paths.
- A bad save is 400 with problems and leaves the file alone; a good save calls restart() once.
- /api/health returns every check even with the model server off and the folder missing.
- Settings POST in --demo mode is 400.
