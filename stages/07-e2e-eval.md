<!-- title: End-to-end eval on Larkspur with one scorecard -->
<!-- files: e2e_eval.py tests/test_e2e_eval.py README.md -->
<!-- test: python3 -m pytest tests/test_e2e_eval.py -q -->
<!-- needs-model: yes -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "Files". Don't touch audits.py, story_rules.py or any labels.json unless they are listed.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named under "Test" and fix your code until it passes. Never edit a test's expected values to make it pass.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.

## Task (PLAN.md step 11)
1. e2e_eval.py: copy samples/larkspur-home-care/watched to a temp folder, point engine at it (WATCHED, STATE in the temp
   folder, TODAY 2026-12-14), run engine.scan_once() until every file is read or 15 minutes pass, then score against
   labels.json and print one scorecard:
   findings matched (by type + keys) / 12, extras; deadlines found with right file and due / 6; email categories / 8;
   cross_links / 4; quotes located / quotes total. `--runs N` repeats N times and prints each run plus the average.
   `--json out.json` writes the numbers. Exit code 1 if findings < 12 or deadlines < 5.
2. README.md: a short "Evaluate" section: how to run it and what the numbers mean. Say the Larkspur data, labels and rules
   were written together, so these scores are optimistic; a blind check on real admin documents is the real number.

## Test: tests/test_e2e_eval.py (calls the model)
Run e2e_eval main with --runs 1 --json tmp.json; assert findings == 12 and deadlines >= 5 in the JSON.
