<!-- title: Daily digest page (/digest), no model -->
<!-- files: digest.py engine.py index.html tests/test_digest.py -->
<!-- test: python3 -m pytest tests/test_digest.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "Files". Don't touch audits.py, story_rules.py or any labels.json unless they are listed.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named under "Test" and fix your code until it passes. Never edit a test's expected values to make it pass.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.

## Task (DESIGN.md section F)
1. New digest.py: `render(state, today) -> str`, one printable HTML page. No script tags, no model, no network.
   Escape every value with html.escape. Sections, each line naming its source file:
   - High findings by money (largest first). Skip any whose story is Resolved or Archived (state["stories"] values whose
     finding.id matches).
   - Deadlines in the next 10 days (items with days 0..10, plus overdue ones marked "overdue"), skipping done items.
   - Emails needing action: files whose "email" dict has category "needs_action" (empty section text if none yet:
     "Email digest not built yet or no emails need action.").
   - What could not be checked: exports missing from audit_sources, files whose hash is None, and audit_error if set.
   Header: business name and today's date. Footer: "Clearview reads your files. It does not send, pay or change anything."
2. engine.py: GET /digest returns render(state copy, TODAY) as text/html; take the state copy under `lock`.
3. index.html: an "Open daily digest" link (href="/digest", target="_blank") in the Overview heading action area.

## Test: tests/test_digest.py (no model)
Build a state by hand: run audits on a tmp copy of samples/larkspur-home-care/watched (engine.run_audits() with
monkeypatched WATCHED/TODAY), plus hand-made items for labels.json deadlines D2 (2026-12-18), D4 (2026-12-22),
D5 (2026-12-16) and D1 (2027-01-15), and one file named `email/<script>alert(1)</script>.eml` with hash None.
- The 6 high findings' titles appear; D2, D4, D5 appear; D1 does not.
- `<script>` never appears in the output; `&lt;script&gt;` does.
- Resolve one high finding's story (set its state to "Resolved"): its title disappears from the high findings section.
