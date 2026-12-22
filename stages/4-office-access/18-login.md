<!-- title: Sign-in required on every page when office access is on -->
<!-- files: engine.py login.html index.html setup.html tests/test_login.py -->
<!-- test: python3 -m pytest tests/test_login.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
Connect users.py to the server. This is security code: refuse by default.

1. `AUTH` is on when AMADEUS_AUTH=on, or when any user exists. With AUTH off, everything works as today and local_only() still applies.
2. AMADEUS_PUBLIC_HOST (for example clearview.office.lan) is the one extra name allowed. local_only() becomes `allowed_origin()`: Host must be
   127.0.0.1, localhost or that name; Origin, if present, must match the Host, and must be https for that name. For POST with AUTH on, Origin is
   required. If AMADEUS_PUBLIC_HOST is set but AUTH is off or there is no active owner, print why and exit 1.
3. One gate at the top of do_GET and do_POST. With AUTH on, only GET /login, POST /api/login and GET /healthz (just "ok") work without a session. A page
   request without one is sent to /login; an API request gets 401. New routes must be covered without anyone having to remember.
4. POST /api/login takes JSON and returns the same message for every failure. Cookie: HttpOnly, SameSite=Strict, Path=/, no Domain, and Secure when the Host is the public
   name. POST /api/logout ends the session.
5. Owner only: /setup, /api/settings, /api/health and /api/folders. Staff get 403, and the page hides those controls. Staff may read, upload, and use /api/action and /api/handled.
6. Limits for every POST: Content-Length must be present and valid; at most 50 MB for uploads and 1 MB for the rest, else 413 without reading the body.
7. Send X-Content-Type-Options nosniff, X-Frame-Options DENY and Referrer-Policy no-referrer on every reply. /api/file also sends Content-Disposition: attachment, except
   for the image types.
8. index.html: the signed-in name and "Sign out" in the sidebar. On a 401 go to /login.

## Test: tests/test_login.py (real server on a free port)
- With AUTH on, go through every route found in the Handler source: each is refused without a session. An unknown route is refused too.
- Sign in, use the API, sign out, and the old cookie no longer works. Staff get 403 on each owner route.
- Wrong Host, wrong Origin and a missing Origin on POST -> 403. A body over the limit -> 413.
- With AUTH off, tests/test_local_only.py still passes unchanged.
