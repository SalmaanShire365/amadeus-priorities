<!-- title: Local model by default, no private addresses in the repo -->
<!-- files: engine.py e2e_eval.py README.md DEMO.md AGENTS.md PLAN.md STAGES-README.md tests/test_backend_defaults.py -->
<!-- test: python3 -m pytest tests/test_backend_defaults.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
Nobody else's install may try to reach the author's own server.

1. engine.py: one constant `BACKEND = os.environ.get("AMADEUS_BACKEND", "ollama")`. Replace every other read of that variable in
   engine.py with BACKEND, and in e2e_eval.py with engine.BACKEND.
2. engine.py: default AMADEUS_LLM_URL becomes `http://127.0.0.1:8080/v1`.
3. engine.py: `OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")`; OLLAMA becomes f"{OLLAMA_URL}/api/chat".
   Use OLLAMA_URL in model_problem() too.
4. e2e_eval.py: before running, use engine.model_problem() for both backends; if it returns a line, print it and exit 2.
5. README.md, DEMO.md, AGENTS.md, PLAN.md, STAGES-README.md: update the defaults and remove every 100.x address. Where the
   author's own server is meant, write `http://<your-model-server>:8080/v1`. CLAUDE.md is a symlink to AGENTS.md: leave it alone.

## Test: tests/test_backend_defaults.py
Read the defaults in a subprocess (`sys.executable -c "import engine; print(...)"`) so other tests aren't affected.
- With the variables unset: BACKEND "ollama", LLM_URL "http://127.0.0.1:8080/v1", OLLAMA "http://127.0.0.1:11434/api/chat".
- With AMADEUS_BACKEND=openai and AMADEUS_LLM_URL set, both are used and ACTIVE_MODEL is the openai model.
- No *.py, *.md, *.html or *.sh file at the repo root, or in scripts/ or tests/, contains the private address prefix. Build that
  prefix by joining strings in the test, so the test doesn't match itself.
