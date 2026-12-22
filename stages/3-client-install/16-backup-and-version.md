<!-- title: Daily backups, restore, and version numbers -->
<!-- files: VERSION engine.py backup.py index.html Dockerfile docs/INSTALL.md tests/test_backup.py -->
<!-- test: python3 -m pytest tests/test_backup.py -q -->
Read AGENTS.md first and follow it. Then do only the task below.
- Change only the files listed under "files" at the top of this prompt. Don't touch audits.py, story_rules.py, the model prompts or any labels.json.
- Do not commit, push, switch branches or open PRs. A script does that after checking your work.
- Run the test named at the top and fix your code until it passes. Never edit an existing test's expected values unless this task says to.
- Keep changes small and in the existing style. Python stdlib plus pypdf, python-docx, openpyxl, pytest only.
- If something here can't be done as written, stop and say why. Don't invent a workaround.

## Task
A bad update or a broken disk must not lose what the owner recorded.

1. VERSION holds 0.1.0. engine.VERSION reads it. state_view() includes "version"; index.html shows it in the footer. Copy it in the Dockerfile.
2. backup.py, stdlib only:
   - `make(data, dest, keep=14)`: a tar.gz of every *.json in the data folder except *.part, named clearview-<version>-<YYYYMMDD-HHMMSS>.tar.gz, mode 0600,
     written to .part then renamed. Open it again and parse each JSON file before trusting it. Only then delete all but the newest `keep` files that match
     our own name pattern. Never delete anything else.
   - `restore(archive, data)`: accept only plain *.json names with no folders, links or "..", all of them valid JSON. Back up the current data first, then
     replace the files. On any problem change nothing.
   - Commands: `python3 backup.py make`, `python3 backup.py list`, `python3 backup.py restore <file>`. Folder: AMADEUS_BACKUPS, default DATA/backups.
3. engine.py: the watcher makes a backup when the newest one is over 24 hours old. Take `lock` while the files are read. A failed backup is logged and shown in
   /api/health; it never stops the watcher. Skip backups in --demo mode.
4. docs/INSTALL.md: updating (back up, change CLEARVIEW_VERSION, `docker compose up -d --build`), rolling back (old version, then restore the matching backup),
   restoring, and copying backups to another disk. Say plainly that a backup on the same disk doesn't protect against losing that disk, and that backups
   hold private information.

## Test: tests/test_backup.py
- make then restore gives back the same bytes. The 15th backup removes only the oldest, and another file in the folder survives.
- An archive with "../x.json", a link, or broken JSON is refused and the data is unchanged.
- restore makes a backup of the current data first. Backup files are mode 0600.
