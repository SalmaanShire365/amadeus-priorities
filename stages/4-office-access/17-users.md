<!-- title: User accounts and sessions (module only) -->
<!-- files: users.py tests/test_users.py -->
<!-- test: python3 -m pytest tests/test_users.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
Write users.py, with no connection to the web server yet. Stdlib only. This is security code: do exactly what is written.

1. users.py works out DATA from AMADEUS_DATA itself, defaulting to its own folder. It must not import engine. Accounts in DATA/users.json (mode 0600, .part then replace()): {name: {"role", "salt", "hash", "active"}}. Roles: "owner" and "staff".
   Names: 2-40 characters of a-z 0-9 . _ - in lower case.
2. Passwords: hashlib.scrypt with n=2**15, r=8, p=1, maxmem=64*1024*1024, dklen=32, and a new secrets.token_bytes(16) salt each time. At least 12
   characters, at most 200. Compare with hmac.compare_digest. For an unknown name, still do one scrypt with a dummy salt, so timing doesn't show which names exist.
3. `check(name, password)` returns the user or None. After 5 failures in 15 minutes for a name, refuse for 15 minutes. Keep the counts in memory
   behind a lock, and cap how many names are tracked at 1000.
4. Sessions in memory only: `start(name)` returns secrets.token_urlsafe(32); store only its sha256. They end after 12 hours, or 60 minutes unused.
   `who(token)` returns the user or None, and checks that the account is still active. `end(token)`, and `end_all(name)` on a password change or when an account is turned off.
5. Commands: `python3 users.py add NAME --role owner|staff`, `passwd NAME`, `disable NAME`, `list`. Read passwords with getpass, twice; never as an
   argument. Refuse to disable the last active owner. Never print or log a password, hash or token. These commands run in another process, so
   the module must re-read users.json when it changes on disk, and end the sessions of anyone whose hash or active flag changed.

## Test: tests/test_users.py
Right and wrong password, short password refused, two users with the same password have different hashes, lockout after 5 and release after 15 minutes
(pass in the clock; don't sleep), both session limits, end_all, a disabled user's session stops working, the file is 0600 and holds no password, and
the last owner can't be disabled.
