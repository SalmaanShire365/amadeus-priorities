<!-- title: Work on a fresh clone: install steps and startup checks -->
<!-- files: engine.py index.html README.md DEMO.md tests/test_startup.py -->
<!-- test: python3 -m pytest tests/test_startup.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
`python3 engine.py --demo larkspur` must either work on someone else's machine or say exactly what is missing.

1. engine.py: `missing_packages()` returns the pip names that can't be found, using importlib.util.find_spec:
   openpyxl -> openpyxl, pypdf -> pypdf, docx -> python-docx. In `if __name__ == "__main__":`, before anything else, if the list
   isn't empty print the names and `python3 -m pip install -r requirements.txt`, then sys.exit(1).
2. engine.py: `model_problem(timeout=3)` checks the active backend: GET {LLM_URL}/models for openai, or /api/tags on the
   Ollama server for ollama. Returns None if it answers, else one line with the URL, the reason, and what to do
   (start the server, or set AMADEUS_BACKEND=ollama). In the main block, run it in a daemon thread and log() the line.
   Never exit for this: the audit checks don't need a model.
3. index.html, auditNotice(): suggest missing or renamed columns only when S.audit_error doesn't start with
   "ModuleNotFoundError". For that error, say a Python package is missing and to install requirements.txt. Keep the sentence
   "This does not mean there are no problems." in both cases.
4. README.md and DEMO.md: before the demo command, add `python3 -m venv .venv`, `source .venv/bin/activate`,
   `pip install -r requirements.txt`. Add "If you can't reach the model server": `ollama pull qwen2.5:3b`, then
   `AMADEUS_BACKEND=ollama python3 engine.py --demo larkspur`. Say a small model may give different deadlines and email categories.

## Test: tests/test_startup.py (no model, no real network)
- missing_packages() is [] here, and returns ["python-docx"] when find_spec is monkeypatched to return None for docx.
- model_problem() returns None against a small local HTTP server answering 200, for each backend's path.
- model_problem() returns a line containing the URL when the port is closed.
