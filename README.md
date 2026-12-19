# Clearview (AMADEUS Priorities)

A local deadline-and-priority engine for small businesses. Point it at the folders where a business keeps its files (notes, emails, invoices, scanned paper, phone photos of receipts) and it builds one dashboard of what needs attention, ranked, with every item traced back to the exact lines it came from.

Everything runs on your own machine through [Ollama](https://ollama.com). No API keys, no cloud, and no file leaves the computer.

> **Status: prototype.** One Python file and one HTML page, built to test the idea. It grew out of [AMADEUS](https://github.com/SalmaanShire365/AMADEUS), a local AI task harness.

## What it does

1. **Watches folders.** The default `watched/` folder, any folder you add by path (a Google Drive or shared-drive folder works), and files you upload from the browser. It rechecks every 5 seconds and skips unchanged files by hash.
2. **Reads every file.** Text files directly. Scans and photos go to Tesseract first; if Tesseract is missing or under 80% confident, a local vision model transcribes the page instead.
3. **Extracts items.** A local model lists everything with a date or an action, one file at a time: deadlines, tasks, customers waiting, events, money owed, open decisions. Each item carries a due date, owner, status and the exact quote it came from.
4. **Reconciles.** One pass over all items merges duplicates found in different files, marks items done when another file shows they happened, and ranks each one urgent / high / normal / low with a one-line reason.
5. **Checks the model.** Plain code, not the model, does the date maths and flags discrepancies.
6. **Shows a dashboard** at http://127.0.0.1:8765.

## Features

- **Needs you now:** KPI tiles for urgent or overdue items, due this week, customers waiting with no reply, discrepancies and files read. Click a tile to filter.
- **Timeline** of deadlines from a week back to two weeks ahead.
- **Every item is traceable:** the source file, the quoted lines highlighted in context, and for scans the original image next to its transcript.
- **Discrepancy flags** so the owner knows when not to trust it:
  - the quoted words aren't actually in the file (possible hallucination)
  - two files give different dates for the same item
  - a day is mentioned but no due date was worked out
  - marked done with no line saying so, or a customer marked done with no reply found
  - several tasks possibly merged into one
  - an item the ranking pass skipped
- **Handles paper:** handwritten notes, scanned invoices, photographed receipts.
- **Private by design:** local models, local files, a local web page.

## Run it

Requirements: Python 3.10+ and Ollama with a text model.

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
| `SPIKE_BUSINESS` | `a small business` | Who the files belong to, used in every prompt and the page header |
| `SPIKE_TODAY` | today's date | The date deadlines are measured from |
| `SPIKE_MODEL` | `qwen2.5:3b` | Ollama model for extracting and ranking |
| `SPIKE_VISION` | `granite3.2-vision:2b` | Ollama vision model for scans and photos |

State is kept in `state.json`. `--fresh` ignores it and reads everything again. To start over with new data, stop the server, empty `watched/`, delete `state.json`.

Readable today: `.txt`, `.md`, `.csv`, `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.webp`, `.bmp`. PDF and Word files show as "can't read yet".

## Sample data

`samples/quill-and-kettle/` is a fictional online tea shop: meeting notes, customer emails, an expenses log and a support policy, dated October 2026.

```bash
cp -r samples/quill-and-kettle/* watched/
SPIKE_BUSINESS="Quill & Kettle, a small online tea shop" SPIKE_TODAY=2026-10-26 python3 engine.py --fresh
```

`testdocs/` holds generated scans for the same shop: a handwritten to-do list, a scanned invoice and a phone photo of a receipt.

## Tools

- `make_scans.py` regenerates `testdocs/`. Needs Pillow and two handwriting fonts in `fonts/`:
  ```bash
  mkdir -p fonts
  curl -sfL -o fonts/Caveat.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/caveat/Caveat%5Bwght%5D.ttf"
  curl -sfL -o fonts/ReenieBeanie.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/reeniebeanie/ReenieBeanie.ttf"
  python3 make_scans.py
  ```
- `compare_readers.py` runs each test scan through Tesseract and the vision models and scores how many key facts each one got right.

## Evaluate

`e2e_eval.py` runs the full pipeline (scan → extract → reconcile → audit → stories → links) against the fictional Larkspur Home Care sample data and scores the results against `samples/larkspur-home-care/labels.json`.

```bash
python3 e2e_eval.py                            # one run, prints a scorecard
python3 e2e_eval.py --runs 3                   # three runs, prints each + average
python3 e2e_eval.py --json out.json            # write scores to out.json
python3 e2e_eval.py --runs 3 --json out.json
```

### Scorecard

| Metric | Description |
|---|---|
| **Findings matched** | Audit findings (type + keys) against labels (expected 12/12) |
| **Extra findings** | Unplanned findings not in labels |
| **Deadlines found** | Deadline titles + source files captured (expected ≥ 5) |
| **Email categories** | needs_action / fyi / ignore classification (expected 8/8) |
| **Cross links** | Findings linked to supporting emails/letters |
| **Quotes located** | Model-quoted text found back in source files |

### Exit codes

- **0** — 12 findings matched and ≥ 5 deadlines found
- **1** — below either threshold

### Expected scores (baseline)

On a model that reads correctly (Qwen 3.6 35B via Ollama or the SERN API):

- Findings: **12/12** (all 12 planned audit issues detected)
- Deadlines: **6/6**
- Email categories: **8/8**
- Cross links: **4/4**
- Quotes: depends on model quality

To use the SERN API instead of Ollama:

```bash
export AMADEUS_LLM_URL=http://100.94.144.23:8080/v1
export AMADEUS_MODEL=qwen3.6-35b
python3 e2e_eval.py
```

## Tech stack

| Layer | What |
|---|---|
| Backend | `engine.py`, Python standard library only: `http.server`, a watcher thread, JSON state file |
| Models | Ollama; structured JSON output for extraction and ranking |
| OCR | Tesseract, falling back to a local vision model |
| Frontend | `index.html` (Clearview design), plain JavaScript, inline SVG timeline, polls `/api/state` every 3 seconds |

## Not built yet

PDF and Word reading, Google Docs export, notifications, and defenses against prompt injection from files in watched folders.
