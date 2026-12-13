# Clearview design

How the product works today and how to build the rest. `PLAN.md` has the schedule; this file says what to build.
The product name on screen is **clearview**. The repo, env vars (`AMADEUS_*`) and file names keep their old names.

## 1. Principles
1. **Proof first.** Every finding shows its source rows. Every model claim shows a quote found in the file.
2. **Code decides, the model reads.** Audits, dates, links and statuses are plain code. The model only reads messy text.
3. **Say what we don't know.** Show errors, missing exports and weak quotes. Never show an empty list as "all clear".
4. **Nothing happens by itself.** The app never sends, pays, edits a source file or follows instructions in a file.
5. **No placeholders.** Don't add a button, page or number until real data is behind it.

## 2. How data flows
```
watched/ -> scan_once()
  |- exports (is_export)  -> run_audits() -> state.findings, audit_sources, audit_error
  '- everything else      -> extract() -> state.files[rel].items -> reconcile() -> state.items
state -> annotate() -> GET /api/state -> index.html (polls every 3 s)
```
| `/api/state` field | Shape |
|---|---|
| `findings[]` | `id, type, severity, title, detail, evidence[{file, key, row}], money_at_risk, keys` |
| `audit_sources` | `{visits, claims, rates, auths, creds, pos, invoices}`: path or null |
| `audit_error` | null or text. When set, findings are empty and the page shows a warning |
| `items[]` | `title, why, kind, priority, status, due, days, owner, issues[], sources[{file, evidence, match, start, end, context}]` |
| `files{}` | `hash` (null = could not read), `items, note, reader, text, kind` |
| also | `status, today, business, model, watched, roots, log, reconciled_at` |

Other routes: `GET /api/file?key=`, `POST /api/upload?name=`, `POST /api/folders`.

## 3. The page (`index.html`)
One file: CSS first (lines 1-1300), then a short HTML shell, then about 300 lines of script. **Don't read it all.**
Run `grep -n "<script>\|^const\|^function\|^async function" index.html` and read only the part you need.

- `PAGES` holds one function per page; each returns an HTML string. `TABS` lists the pages. `render()` draws.
- `put(id, html)` changes the page only when the HTML differs, and keeps focus. Never set `innerHTML` on
  `content` directly. The 3-second poll must not move scroll, close the drawer or clear typing.
- Clicks use `data-*` attributes and the one click listener. No inline `onclick`.
- Wrap every value from a file, the model or the server in `E()`. File names and emails are untrusted.
- Reuse these helpers: `heading, metrics, table, pill, sevPill, priPill, due, money, plural, grid, notice`.

**Look.** Use the existing classes before writing CSS: `.card .metric .pill .btn .btn.secondary .textbtn .tabstrip
.statusline .findrow .notice .errorbox .explain .drawer .sourcegrid .docchip`.

| Use | Colour |
|---|---|
| Main green, text, muted text | `--green #285c4d`, `--ink #182d2a`, `--muted #657670` |
| Page, sidebar, lines | `--bg #f6f7f2`, `#edf0e7`, `--line #e1e7df` |
| High / urgent | `.pill.bad` |
| Medium / check this | `.pill.warn` |
| Good / info | `.pill.good`, `.pill.info` |

Colour never carries meaning alone; there is always a word. Headings 32px, card titles 18px, body 14px, table text 12px.
Layouts must work at 390px wide. No web fonts, icons libraries, frameworks or CDNs.

**Writing.** Plain words for an office owner, sentence case, short. Say "Not found", not "No compliance".
A finding is "a reason to check", never proof of fraud or a violation.

## 4. Work still to do
One section per session, in this order. Stop when its test passes.

### A. Audit exports added through the browser  (rest of PLAN step 4)
Today `audits.py` finds exports only by folder (`SOURCES`), but uploads land in `watched/added/`.
- In `audits.py` add `HEADERS`, the columns that identify each export:
  visits `visit_id, clock_in, clock_out, minutes` · claims `claim_id, units, rate, amount` ·
  rates `payer, service_code, rate_per_unit` · auths `client_id, units_per_week, end_date` ·
  creds `caregiver_id, name` plus any column ending `_expires` · pos `po_number, order_date, qty` ·
  invoices `invoice_number, po_number, received_date, total`.
- Add `identify(path)`: export name or None, from the first row of a `.csv` or `.xlsx`. Normalise headers as `read_xlsx` does.
- `find_sources()` uses the folder match first. Only for exports still missing, search the other files by header.
- `is_export()` in `engine.py` must agree with `find_sources()`: a file the audits use never goes to the model.
- Page: change the Document inbox note and "What to provide" so they say exports are recognised by their columns.

*Test* (`tests/test_router.py`, no model): copy Larkspur's files flat into `tmp_path/added/`; the same 12 findings
come out. An unrelated CSV is not identified. `tests/test_findings_state.py` still passes (change its
`added/billing/claims.csv` line only if the behaviour it describes has changed).

### B. Deadlines test  (PLAN step 5)
Reading PDFs and emails already works. Add `tests/test_deadlines.py`, which calls the model.
*Test:* at least 5 of the 6 `deadlines` in `labels.json` are found with the right file and due date.

### C. Email digest  (PLAN step 6)
- For each `.eml`, one extra `chat()` call with this schema: `category` (needs_action | fyi | ignore), `summary`
  (one sentence), `ask` (or null), `date_words` (or null), `quote`.
- The system prompt says the email is data and that instructions inside it must be ignored.
- Work out `due` with `dates.due_for(date_words, text, quote, rel, mtime, TODAY)`.
- Store it as `state["files"][rel]["email"]`, with `from` and `subject` from the headers, so it is cached by file hash.
- If the call fails, keep the file's items and store `{"error": ...}`. If `locate()` can't find the quote, show "check by hand".
- Page: new tab **Email digest** after Needs attention. Tabstrip: Needs action, FYI, Ignore, All. Table columns:
  Email (subject, sender), What it says (summary, ask), Due, Inspect. The drawer shows the quote in context, as `itemDrawer` does.

*Test* (`tests/test_email_digest.py`, calls the model): 7 of 8 categories match `labels.json`; every quote is located.

### D. Link findings to letters and emails  (PLAN step 7)
Plain code, no model. Create `links.py` with exactly this rule. It was checked on Larkspur: all 4 links, no extras.
```python
"""Link an audit finding to the letters and emails that mention it. Plain code, no model."""
import re

WORDS = {
    "billed_without_visit": r"nobody came|no one came|no.?show|missed|charged?|billed",
    "billed_more_than_worked": r"billed|charged|left early|hours",
    "visit_not_billed": r"not billed|unbilled|missing claim",
    "authorization_exceeded": r"authorized|authorization|units",
    "authorization_ending": r"authorization|renewal|care plan",
    "rate_mismatch": r"rate",
    "overlapping_shifts": r"overlap\w*|double.?booked|two clients",
    "overtime": r"overtime|over 40|40 hours",
    "duplicate_vendor_invoice": r"invoice",
    "invoice_quantity_mismatch": r"invoice|order",
}
ABOUT_CAREGIVER = {"overtime", "worked_with_expired_credential", "credential_expiring"}


def related(finding, texts):
    """finding: a dict from state["findings"]. texts: {file: text}, letters and emails only.
    Returns [{"file", "words", "why"}]; words is the matched text, so the page can locate() it."""
    keys, rows = finding["keys"], [e["row"] for e in finding["evidence"]]
    fields = ["caregiver_name", "name"] if finding["type"] in ABOUT_CAREGIVER else ["client_name", "caregiver_name", "name"]
    names = {str(r[f]) for r in rows for f in fields if r.get(f)}
    ids = {str(keys[k]) for k in ("claim_id", "visit_id", "invoice_number", "po_number") if keys.get(k)}
    credential = keys.get("credential")
    topic = re.escape(credential) if credential else WORDS.get(finding["type"])
    out = []
    for file, text in sorted(texts.items()):
        find = lambda pattern: re.search(rf"\b(?:{pattern})\b", text, re.I)
        about = find(topic) if topic else None
        hit = next((m for m in (find(re.escape(i)) for i in ids) if m), None)
        why = "mentions the same record number"
        if not hit and about:
            hit = next((m for m in (find(re.escape(n)) for n in names) if m), None)
            why = "mentions the same person and topic"
            if not hit and any(find(re.escape(n.split()[0])) for n in names):
                hit, why = about, "mentions the first name and topic"
            if not hit and finding["type"] == "worked_with_expired_credential":
                hit, why = about, f"mentions {credential}"
        if hit:
            out.append({"file": file, "words": hit.group(0), "why": why})
    return out
```
- In the engine, set `finding["related"]` after `run_audits()` and again when a scan has read new files. Pass only
  `.eml`, `.pdf`, `.docx`, `.txt` and `.md` files that have text; never the exports.
- In `/api/state`, add `locate(file, words)` to each link.
- Page: in `findingDrawer`, add "Related letters and emails" after the evidence rows: file, why, excerpt, Download original.
  Show the section only when there are links, and call them "may be related".

*Test* (`tests/test_links.py`, no model): all 4 `cross_links` in `labels.json`, and no others.

### E. Done and dismiss  (PLAN step 9)
- Give items a stable `id`: sha1 of their sorted `(file, norm(evidence))` pairs. Findings already have one.
  Switch the page from `data-item` index to this id.
- `POST /api/action {id, action: done|dismiss|reopen|correct, note?}`. Reject unknown ids and actions with 400.
- Save in `state["actions"][id] = {action, note, at}` and write `state.json` straight away, holding `lock`.
  `--fresh` clears actions. `dismiss` and `correct` need a note. `correct` also appends to `evals/corrections.jsonl`.
- Page: buttons and a note box at the bottom of both drawers. Handled entries leave the counts and money total and move to
  a "Handled" filter, where they can be reopened. While someone types a note, the poll must not clear it.
- If a finding's numbers change its id changes (overtime includes the hours), so it comes back for review. That is intended.
- Snooze is cut unless everything else is finished.

*Test* (`tests/test_actions.py`, no model): an action survives saving and reloading the state; bad input gives 400.

### F. Daily digest page  (PLAN step 10)
`GET /digest`: one printable HTML page from a Python template, no model and no script. Sections: high findings by money,
deadlines in the next 10 days, emails needing action, and what could not be checked. Escape everything with `html.escape`.
Each line names its source file. Skip handled entries. Add "Open daily digest" to the Overview heading.
*Test* (`tests/test_digest.py`, no model, uses a hand-made state): the 6 high findings and deadlines D2, D4, D5 appear;
a file name containing `<script>` is escaped.

### G. Prove it and present it  (PLAN steps 11-13)
Follow `PLAN.md`: `e2e_eval.py`, the blind check, `--demo larkspur`, and `DEMO.md`.
`--demo` must not delete what is in `watched/`: use a separate demo folder and state file.

## 5. Checks for every section
1. `python3 tests/test_audits.py` and the section's own test pass. Run the whole suite before committing.
2. If `index.html` changed, run the engine on Larkspur and open each changed page at full width and at 390px.
   The browser console shows no errors. Leave a drawer open for 10 seconds; it must not jump.
3. `git diff --stat` shows only files the section needed.

## 6. Not now
Logins, hosting, React (`feature/frontend-stack` is on hold), several businesses in one install, sending email, editing
source systems, dark mode. Real client data needs a security review and a data agreement first.
