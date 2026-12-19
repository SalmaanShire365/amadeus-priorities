<!-- title: Today page: what needs me, what changed, what I can stop worrying about -->
<!-- files: index.html tests/test_today_page.py -->
<!-- test: python3 -m pytest tests/test_today_page.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "Files". Don't touch audits.py, story_rules.py or any labels.json unless they are listed.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named under "Test" and fix your code until it passes. Never edit a test's expected values to make it pass.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.

## Before you edit index.html
Read DESIGN.md section 3. Don't read the whole file: `grep -n "<script>\|^const\|^function\|^async function" index.html`,
then read only PAGES.stories, storyDrawer, drawDrawer, the click listener and setFolder.

## Task
1. TABS: put ["stories", "Today", "◎"] first. Default `view = "stories"`.
2. storyPill: Archived with an owner shows "Dismissed"; Confirmed is "bad".
3. PAGES.stories: heading "What needs you today?". metrics: Needs you (count; note "N need your review"), Money at risk
   (sum of money on open stories), Changed in 7 days, Settled in 7 days. Then a twocol: left "What needs my attention?"
   (Needs Attention, Awaiting Review, Confirmed; sorted high→low severity, then money); right "What changed?" (latest
   non-history event in 7 days, newest first) and "What can I stop worrying about?" (Resolved or Archived with
   resolved_on in the last 7 days, with why). Below: "Keeping an eye on" for Monitoring stories, only when there are any.
   Each row: title, why, then pills: state, area (areaOf(kind)), money when open, "records disagree" (warn) when it has
   conflicts and is open, "you confirmed" when owner.action is confirm.
4. storyDrawer for every kind:
   - The conflict as a notice: "The records disagree. Clearview shows both and doesn't pick one." with both sides
     (label · file name).
   - "What do you want to do?": textarea id="owner-note", buttons with data-act and data-sid: confirm ("This is a real
     problem", hidden when Confirmed), resolve ("Mark resolved"), dismiss ("Dismiss") while open; only reopen when settled.
     Say that resolve and dismiss need a reason and that a new record brings it back.
   - Proof cards from fact.proof.rows (fall back to [fact.proof]); "What was flagged" cards with MARK[kind] fields
     highlighted; "How records were matched" from fact.matched.
   - Bottom notice: the credential wording for credential kinds, otherwise "A story is a reason to check, not a billing
     or compliance decision. Check the original record before changing a claim, schedule or payment."
5. `async function ownerAction(id, action)`: POST /api/action {id, action, note from #owner-note}; on error show the
   error with notice(); on success clear the note, notice() a short line, then tick(). Wire data-act into the one click listener.
6. drawDrawer: when it replaces the drawer body, keep #owner-note's value, focus and caret, so the 3-second poll never
   clears typing.

## Test: tests/test_today_page.py (no model, no browser)
Read index.html as text and assert: TABS starts with ["stories", "Today"; `view = "stories"`; it contains
`id="owner-note"`, `data-act=`, `"/api/action"`, `async function ownerAction`; every `${s.` and `${r.` and `${e.` value
inside storyDrawer is wrapped in E( ) except numbers produced by plural()/money()/day() (check with a regex over the
storyDrawer function text: no `${s.title}`, `${s.why}`, `${e.what}`, `${e.why}` without E). Also start engine.Handler on a
free port in a thread (ThreadingHTTPServer) and GET / returns 200 with "clearview" in the body.
After the test passes, also check by hand if you can: run the engine on Larkspur, open the page at full width and 390px.
