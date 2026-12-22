<!-- title: Read-only demo page, ready for Vercel -->
<!-- files: index.html export_demo.py demo_vercel.json DEMO.md README.md tests/test_demo_page.py -->
<!-- test: python3 -m pytest tests/test_demo_page.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

Read DESIGN.md section 3 before editing index.html.

## Task
When window.CLEARVIEW_DEMO is true, index.html is a read-only page served from static files. Without it, nothing changes.

1. index.html: `const DEMO = window.CLEARVIEW_DEMO === true;`
   - tick(): fetch "state.json" instead of "/api/state", once, with no setInterval.
   - Add `fileUrl(key)`: DEMO -> "files/" + each path segment encoded with encodeURIComponent; otherwise "/api/file?key=...". Use it for every
     download link and scan image.
   - In DEMO hide: every Add files / Add folder control, the watch-folder form, drag and drop, and all owner buttons and note boxes in the
     story and item drawers. ownerAction, itemAction, upload and setFolder return immediately in DEMO.
   - Filters, search, tabs, drawers and exporting findings still work.
   - A banner at the top of every page that can't be closed: "Demo with fictional data. Larkspur Home Care, its clients, staff and records are
     invented. Read-only: nothing you do here is saved."
   - Status says "Demo", not "Up to date".
2. demo_vercel.json at the repo root, which build() copies to out/vercel.json. The Vercel project's Root Directory is demo-site, so Vercel never sees the Python
   code. It needs no build settings, only these headers on every path: X-Content-Type-Options nosniff,
   Referrer-Policy no-referrer, X-Frame-Options DENY, X-Robots-Tag noindex, and a Content-Security-Policy with default-src 'self', script-src and
   style-src 'self' 'unsafe-inline', img-src 'self' data:, connect-src 'self', object-src 'none'. If index.html loads anything from another host, stop and say so.
3. DEMO.md: a "Public demo" section: run `python3 export_demo.py` with the model server on, preview with `python3 -m http.server -d demo-site 8080`,
   commit demo-site/, then in Vercel import the repo with Root Directory `demo-site`, framework "Other" and no build command. README.md: one line pointing to it.

## Test: tests/test_demo_page.py (read the files as text; no browser)
- index.html contains the DEMO constant and the banner text, and "/api/file" appears only inside fileUrl().
- Each of ownerAction, itemAction, upload and setFolder has a DEMO return as its first statement.
- setInterval is only reached when not DEMO.
- demo_vercel.json is valid JSON with all the headers above, and build() copies it.
