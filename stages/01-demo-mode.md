<!-- title: Demo mode: engine.py --demo larkspur, and DEMO.md -->
<!-- files: engine.py .gitignore DEMO.md tests/test_demo.py -->
<!-- test: python3 -m pytest tests/test_demo.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "Files". Don't touch audits.py, story_rules.py or any labels.json unless they are listed.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named under "Test" and fix your code until it passes. Never edit a test's expected values to make it pass.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.

## Task
`python3 engine.py --demo larkspur` starts a clean Larkspur demo without touching watched/ or state.json.

1. Near the top of engine.py, BEFORE the WATCHED / STATE / BUSINESS / TODAY constants are set (the prompts are f-strings
   built at import time), add `_demo_setup(argv)` and call it with sys.argv:
   - Does nothing unless "--demo" is in argv. The word after it must be "larkspur"; anything else prints an error and
     calls sys.exit(2).
   - Demo folder = HERE / "runs" / "demo-larkspur". Delete that folder if it exists (only that folder), then copy
     samples/larkspur-home-care/watched to <demo folder>/watched.
   - os.environ.setdefault: AMADEUS_WATCHED = demo watched folder, AMADEUS_STATE = <demo folder>/state.json,
     SPIKE_TODAY = "2026-12-14", SPIKE_BUSINESS = "Larkspur Home Care, a home care agency".
   - Append "--fresh" to argv if missing. Return the dict of the four values.
2. Add `runs/demo-*/` to .gitignore.
3. Write DEMO.md, a 10-minute script in plain words for showing an owner:
   - Before the demo: SERN llama-server running (otherwise letters and emails show "could not read"); run it once; close other apps.
   - Start with `python3 engine.py --demo larkspur` and open http://127.0.0.1:8765.
   - The 12 findings, each opening to the rows behind it. Harold Voss: claim 16 units vs visit 12.
   - Ben Carter's expired CPR: 2 visits worked after expiry; the state survey letter is listed as related.
   - New evidence: `cp samples/larkspur-home-care/demo/caregiver_credentials_2026-12-14.xlsx runs/demo-larkspur/watched/hr/`
     and within 5 seconds the CPR story is resolved, with the old and new dates as proof.
   - What it never does: send, pay or edit a file. A finding is a reason to check, not a compliance decision.

## Test: tests/test_demo.py (no model, no server)
- `_demo_setup(["engine.py", "--demo", "larkspur"])` returns the four values, and the demo watched folder holds the same
  relative file paths as samples/larkspur-home-care/watched.
- Put a stray file in the demo folder, call it again: the stray file is gone.
- `["engine.py", "--demo", "nope"]` raises SystemExit with code 2.
- `["engine.py"]` returns None and changes nothing.
- The repo's own watched/ folder has the same file list before and after.
Use monkeypatch to restore os.environ (monkeypatch.delenv for the four keys before calling).
