# PLAN: home-care back-office auditor POC (demo by Sat 19 Dec 2026)

## What we're showing

A local "detective" for home-care and assisted-living offices. It watches the folder where the office keeps
its exports and paperwork and shows the owner what's wrong or due, with proof for every item:

- **Hours vs billing:** billed more than worked, billed with no visit, visits never billed, over authorized
  units, wrong contract rate, one caregiver at two clients at once, overtime.
- **Compliance:** caregivers working with an expired credential, credentials or authorizations about to
  expire, deadlines in state letters and case-manager emails.
- **Purchasing:** duplicate vendor invoices, invoiced quantity different from the order.
- **Email digest:** every email sorted into needs action / FYI / ignore, one line each, with the quote.
- **Cross-links:** a finding is linked to the email or letter that backs it up (the family complaint that
  confirms a phantom claim; the state letter that already cited missing CPR records).

Pitch line: *the checks are plain code, so they're exact and explainable; the model only reads the messy
text, and everything it says comes with a quote from the file.*

Demo data: `samples/larkspur-home-care/` (fictional agency, "today" = Mon 14 Dec 2026, 12 planted findings,
6 deadlines, 8 emails; answers in `labels.json`). Never put real client or resident data in this repo.

## Architecture (keep the spike's shape; no rewrite this week)

```
watched/ ──> scan_once (hash) ──┬─ structured CSV/XLSX (known headers) ──> audits.py ──> findings
                                └─ text: txt/md/pdf/docx/eml/images ──> extract (LLM, quotes) ──> items
                                                                      └─ eml ──> email digest (LLM)
findings + items + emails ──> cross-links (plain code: names, IDs) ──> state.json ──> index.html, /digest
owner actions (done / snooze / correct) ──> state.json + evals/corrections.jsonl
```

- Server stays stdlib `http.server`; state stays `state.json`. SQLite/FastAPI come after the POC.
- Model: any OpenAI-compatible endpoint. Dev and demo: llama-server on SERN
  (`http://100.94.144.23:8080/v1`, model `qwen3.6-35b`). Keep Ollama working as a fallback backend.
- `audits.py` never calls a model. `dates.py` does all date maths.

## Status (13 Dec 2026)
- Done: steps 1, 2, 3. The Clearview dashboard replaced the old page.
- Step 4: findings are in `/api/state` with stable ids, and exports in their folders skip the model. Still to do:
  recognise exports by their columns (`DESIGN.md` A).
- Step 5: reading letters and emails works; the test is missing (`DESIGN.md` B).
- Step 8: done except the email digest and related documents (`DESIGN.md` C and D).
- Next: `DESIGN.md` A to G, in order.

## Steps

Each step is one session: OpenCode builds it, you review the diff, run the test, commit.
Use `claude` for step planning when unsure, and to review before merging to main.

### Day 1 (Sun 13): foundation
1. **Repo cleanup.** Delete `engine.before-*.py`, `engine.py.rej`, `*.patch`, `__pycache__/`. Add
   `requirements.txt` (pypdf, python-docx, openpyxl, pytest). Commit.
   *Test:* `python3 tests/test_audits.py` prints "all 12 planted findings matched".
2. **OpenAI-compatible model backend.** In `engine.py`, replace `_chat_once`'s Ollama call with a backend
   chosen by `AMADEUS_LLM_URL` (default `http://100.94.144.23:8080/v1`) and `AMADEUS_MODEL`
   (default `qwen3.6-35b`). Use `/chat/completions` with
   `response_format={"type":"json_schema","json_schema":{"name":"out","schema":schema}}`,
   `max_tokens=cap`, `temperature`, and `chat_template_kwargs={"enable_thinking": false}`.
   `finish_reason == "length"` raises `RunawayOutput`. Keep `AMADEUS_BACKEND=ollama` for the old path.
   *Test:* `python3 eval.py` on the Acme set runs end to end against SERN and prints a scorecard.

### Day 2 (Mon 14): read every file type
3. **Readers.** Add `.pdf` (pypdf), `.docx` (python-docx), `.eml` (stdlib `email`: From, Date, Subject,
   body), `.xlsx` (openpyxl, rendered as CSV text). Image OCR stays as is.
   *Test:* new `tests/test_readers.py`: every file in `samples/larkspur-home-care/watched` returns non-empty
   text; the PDF text contains "December 22, 2026"; the .eml text contains its Subject line.
4. **Router + audits in the loop.** Files whose CSV/XLSX headers match a known export (EVV, claims,
   authorizations, payer rates, credentials, POs, vendor invoices) skip LLM extraction. After every scan,
   run `audits.run_all(WATCHED, TODAY)` and store `state["findings"]` with a stable id
   (sha1 of type + sorted keys). Expose them in `/api/state`.
   *Test:* fresh run on Larkspur: `/api/state` has 12 findings; `tests/test_audits.py` still passes.

### Day 3 (Tue 15): the model's part
5. **Deadlines from letters and email.** Run the existing extract on `.pdf`/`.eml`/`.docx` text.
   *Test:* new `tests/test_deadlines.py` (runs the model): at least 5 of the 6 `labels.json` deadlines found
   with the right due date.
6. **Email digest.** One model call per `.eml` → `{category: needs_action|fyi|ignore, summary, ask,
   date_words, quote}`. Due dates via `dates.py` from the email's own Date header. Store `state["emails"]`.
   Verify the quote is in the email (reuse `locate`).
   *Test:* at least 7 of 8 categories match `labels.json`; every quote verified.
7. **Cross-links (plain code).** For each finding, collect names and IDs from its evidence rows (client and
   caregiver names, claim/invoice/PO numbers, credential words like CPR, "overtime"/"40 hours" for overtime)
   and link any email/letter whose text mentions them. Match full names, and first names only when paired
   with a type keyword (the payroll email says "Maria is over 40 hours"). Store as `related` on the finding.
   *Test:* all 4 `cross_links` in `labels.json` are found.

### Day 4 (Wed 16): dashboard
8. **Findings on the dashboard.** New tiles: Money at risk (sum), Audit flags, Compliance due, Needs reply.
   Findings list grouped by type, severity colour. Drawer: evidence rows as a small table with the
   offending field highlighted, plus related documents (click to open the quoted text).
   Email digest panel: one line per email, category chip, quote on click.
   *Test:* open http://127.0.0.1:8765 with Larkspur loaded; every finding opens and shows evidence.

### Day 5 (Thu 17): owner actions + digest
9. **Actions.** `POST /api/action {id, action: done|snooze|dismiss|correct, until?, note?}` persisted in
   `state["actions"]` (keyed by stable id, so it survives re-scans). Done/dismissed items move to a
   collapsed "Handled" section; snoozed ones hide until the date. Corrections append to
   `evals/corrections.jsonl`.
   *Test:* mark a finding done, restart the engine, it is still done.
10. **Daily digest page.** `GET /digest`: today's date, top findings by severity and money, deadlines in the
    next 10 days, emails needing action, each with a link to its proof. Template only (no model) so it can't
    invent anything. Printable.
    *Test:* `/digest` on Larkspur lists the 6 high findings and D2, D4, D5.

### Day 6 (Fri 18): prove it
11. **End-to-end eval.** `e2e_eval.py`: fresh run on Larkspur, score findings, deadlines, digest and
    cross-links against `labels.json`, print one scorecard. Run it 3 times (model variance).
12. **Blind check.** 10-15 real Supportive Living admin documents (vendor invoices, licensing letters,
    emails; nothing about residents or clients), labelled by hand *before* running. Report the honest
    gap vs Larkspur in the demo notes.

### Day 7 (Sat 19): demo
13. **Demo mode.** `python3 engine.py --demo larkspur` copies the sample into `watched/`, sets today to
    2026-12-14, starts fresh. Write `DEMO.md`: a 10-minute script (phantom claim + family email → expired CPR
    + state letter → authorization ending + county email → digest → mark done).
    Rehearse twice on the machine you'll present on.

## If we fall behind, cut in this order
Snooze (keep done/dismiss), folder-adding UI, blind check size (go to 5 docs), image OCR in the demo,
email digest "ask" field.

## Risks to watch
- **Model JSON:** llama-server's grammar should keep JSON valid; `RunawayOutput` retry stays.
- **Optimistic scores:** we wrote the Larkspur data, labels and rules. The blind check is the real number.
- **Untrusted text:** emails can contain instructions. The model only summarises; it never triggers actions,
  and audits never depend on model output.
- **Real records later:** a pilot with real client data needs a data-handling agreement and a security
  review first. Local-only helps, but it doesn't settle that on its own.
