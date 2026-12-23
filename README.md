# Clearview

A local deadline-and-priority engine for small businesses and back-office teams. Point it at the folders where a business keeps its files — notes, emails, invoices, scanned paper, phone photos of receipts — and it builds one dashboard of what needs attention, ranked, with every item traced back to the exact lines it came from.

Everything runs on your own machine or a local server. No API keys, no cloud, and no file leaves the computer.

> **Status: prototype.** One Python server and one HTML dashboard, built to test the idea. It grew out of [AMADEUS](https://github.com/SalmaanShire365/AMADEUS), a local AI task harness.

## What it does

1. **Watches folders.** The default `watched/` folder, any folder you add by path, and files you upload from the browser. It rechecks every 5 seconds and skips unchanged files by hash.
2. **Reads every file.** Text files directly. Scans and photos go to Tesseract first; if Tesseract is missing or under 80% confident, a local vision model transcribes the page instead.
3. **Extracts items.** A local model lists everything with a date or an action, one file at a time: deadlines, tasks, customers waiting, events, money owed, open decisions. Each item carries a due date, owner, status and the exact quote it came from.
4. **Reconciles.** One pass over all items merges duplicates found in different files, marks items done when another file shows they happened, and ranks each one urgent / high / normal / low with a one-line reason.
5. **Checks the model.** Plain code, not the model, does the date maths, audit rules and conflict detection.
6. **Tells stories.** Audit findings become "stories" that collect every record about a situation, track changes, and show what can be stopped worrying about.
7. **Shows a dashboard** at http://127.0.0.1:8765.

## Features

- **Today page:** KPI tiles for urgent or overdue items, due this week, customers waiting with no reply. A timeline shows deadlines from a week back to two weeks ahead.
- **Operational stories:** every audit finding becomes or joins a story. Stories are grouped into "Needs your attention", "What changed", "What can I stop worrying about" and "Keeping an eye on".
- **Owner actions:** confirm, resolve, dismiss and reopen stories and items. Handled items leave the counts and move to the "Handled" filter on the Today page, with your note on record. Dismissed items require a note.
- **Every item is traceable:** the source file, the quoted lines highlighted in context, and for scans the original image next to its transcript.
- **Discrepancy flags** so the owner knows when not to trust it: the quoted words aren't actually in the file, two files give different dates, a day is mentioned but no due date was worked out, and more.
- **Handles paper:** handwritten notes, scanned invoices, photographed receipts.
- **Email digest:** every email sorted into needs-action, FYI or ignore, with a one-line summary and the quote.
- **Daily digest page:** a printable summary of top findings, deadlines and action items, generated from plain data — no model involved.
- **Audit findings:** deterministic checks on structured exports (hours vs billing, credentials, authorizations, purchasing). Every finding links to its source rows.
- **Private by design:** local models, local files, a local web page.

## Quick start

### Prerequisites

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If a package is missing, `python3 engine.py` prints its name and `python3 -m pip install -r requirements.txt`, then exits.

### Run the demo (recommended)

A ready-made fictional demo of a home-care agency is included:

```bash
python3 engine.py --demo larkspur
# open http://127.0.0.1:8765
```

This loads a full week of Larkspur Home Care exports, emails and a state letter. "Today" is set to Monday 14 Dec 2026. The dashboard shows 12 audit findings, 6 deadlines and 8 emails — all invented for the demo.

### If you can't reach the model server

The audit checks don't need a model, but letters and emails do. Use a small local model with Ollama instead:

```bash
ollama pull qwen2.5:3b
AMADEUS_BACKEND=ollama python3 engine.py --demo larkspur
```

A small model may give different deadlines and email categories than the ones described in `DEMO.md`. The engine checks the model server in the background every 60 seconds and logs the URL it tried, the reason and what to do; the dashboard warning clears once the server answers.

### Run against your own data

```bash
ollama pull qwen2.5:3b
SPIKE_BUSINESS="Acme Plumbing, a two-van plumbing company" python3 engine.py --fresh
# open http://127.0.0.1:8765
```

Then drop files into `watched/`, upload them from the page, or add a folder by its full path.

For scans and photos, also install Tesseract and a vision model (optional; Pillow makes vision calls faster by downscaling images):

```bash
sudo pacman -S tesseract tesseract-data-eng     # or apt / brew install tesseract
ollama pull granite3.2-vision:2b
pip install pillow
```

### Settings

| Variable | Default | Meaning |
|---|---|---|
| `AMADEUS_PORT` | `8765` | Port the dashboard is served on |
| `SPIKE_BUSINESS` | `a small business` | Who the files belong to, used in every prompt and the page header |
| `SPIKE_TODAY` | today's date | The date deadlines are measured from |
| `SPIKE_MODEL` | `qwen2.5:3b` | Ollama model for extraction and ranking |
| `SPIKE_VISION` | `granite3.2-vision:2b` | Ollama vision model for scans and photos |
| `AMADEUS_LLM_URL` | `http://127.0.0.1:8080/v1` | OpenAI-compatible endpoint (used for local model server) |
| `AMADEUS_MODEL` | `qwen3.6-35b` | Model name for the OpenAI-compatible endpoint |
| `AMADEUS_BACKEND` | `ollama` | `ollama` for local Ollama, `openai` for the compatible endpoint |

State is kept in `state.json`. `--fresh` ignores it and reads everything again. To start over with new data, stop the server, empty `watched/`, delete `state.json`.

Readable today: `.txt`, `.md`, `.csv`, `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.webp`, `.bmp`. PDF and Word files show as "can't read yet".

## How it works

### Architecture

```
watched/ ──> scan_once (hash) ──┬─ structured CSV/XLSX (known headers) ──> audits.py ──> findings
                                └─ text: txt/md/pdf/docx/eml/images ──> extract (LLM, quotes) ──> items
                                                                      └─ eml ──> email digest (LLM)
findings + items + emails ──> reconcile() ──> state.json ──> index.html, /digest
owner actions ──────────────> state.json
```

- Server stays stdlib `http.server`; state stays `state.json`.
- Model: any OpenAI-compatible endpoint. Dev and demo: `http://<your-model-server>:8080/v1`. Keep Ollama working as a fallback backend.
- `audits.py` never calls a model. `dates.py` does all date maths. `handled.py` tracks owner actions with no model calls.
- `stories.py` and `story_rules.py` build operational stories from audit findings. `links.py` links findings to related letters and emails using plain code.

### Page layout

The dashboard has 6 tabs:

| Tab | What it shows |
|---|---|
| **Today** | Stories, timeline, priority findings and items from documents — everything in one place |
| **Email digest** | Every email sorted into needs-action, FYI or ignore |
| **Audit findings** | Deterministic checks on structured exports |
| **Document inbox** | Files the server has watched |
| **What to provide** | Missing exports the checks need |
| **Activity & exports** | State and export history |

### Operational stories

Every audit finding becomes a story that collects every record about a situation:

- **Needs attention** — open or requires your review
- **What changed** — events in the last 7 days
- **What can I stop worrying about** — resolved in the last 7 days, with proof
- **Keeping an eye on** — not urgent yet, but watched
- **Dismissed** — open one to read your note or bring it back

Stories are resolved only with proof. Silence is not resolution: if a problem stops showing up, it moves to "Awaiting Review" unless the same records are still there and now pass the check.

## Running tests

```bash
python3 tests/test_audits.py         # audit rules (fast, no model)
python3 -m pytest tests/ -q           # full suite (some call the model)
python3 e2e_eval.py                   # end-to-end scorecard on Larkspur demo data
```

284 tests in the full suite. Tests that call the model need the SERN llama-server running; they are skipped gracefully when unreachable.

## Sample data

| Folder | What |
|---|---|
| `samples/larkspur-home-care/` | Fictional home-care agency, 12 findings, 6 deadlines, 8 emails |
| `samples/quill-and-kettle/` | Fictional online tea shop |
| `evals/docs/` | Acme Plumbing eval data, with expected labels |
| `testdocs/` | Generated scans for testing OCR |

## Tools

- `make_scans.py` — regenerates `testdocs/`. Needs Pillow and handwriting fonts:
  ```bash
  mkdir -p fonts
  curl -sfL -o fonts/Caveat.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/caveat/Caveat%5Bwght%5D.ttf"
  curl -sfL -o fonts/ReenieBeanie.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/reeniebeanie/ReenieBeanie.ttf"
  python3 make_scans.py
  ```
- `compare_readers.py` — runs each test scan through Tesseract and vision models, scores how many key facts each got right.
- `e2e_eval.py` — full pipeline scorecard: findings matched, deadlines found, email categories, cross links, quotes located.
- `scripts/run-stages.sh` — builds Clearview stage by stage using OpenCode + Qwen, with automatic retry and PR creation. See `STAGES-README.md`.

## Tech stack

| Layer | What |
|---|---|
| Backend | `engine.py`, Python standard library: `http.server`, watcher thread, `state.json` |
| Audit rules | `audits.py` — deterministic checks, no model |
| Stories | `stories.py` + `story_rules.py` — state machine from findings, no model |
| Links | `links.py` — plain code matching names and IDs to letters/emails |
| Handled | `handled.py` — owner done/dismiss/reopen, no model |
| Dates | `dates.py` — all date maths, never in the model |
| Digest | `digest.py` — printable HTML page from data only |
| Models | Ollama or OpenAI-compatible endpoint; structured JSON for extraction and ranking |
| OCR | Tesseract, falling back to a local vision model |
| Frontend | `index.html`, plain JavaScript, inline SVG timeline, polls `/api/state` |
| Tests | pytest: 284 tests |

## Not built yet

Google Docs export, push notifications, dark mode, multiple businesses in one install, sending email, or editing source systems. Real client data needs a security review and a data agreement first.
