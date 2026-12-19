# Operational stories

Clearview's main object is a **story**: one real situation ("Ben Carter's CPR has expired") that collects every
record about it and changes state as new records arrive. Stories answer three questions:

1. What needs my attention today?
2. What changed?
3. What can I stop worrying about?

This replaces `DESIGN.md` section E (done and dismiss) and uses section D (links) for "may be related".

## 0. Built so far (demo, 19 Dec 2026)
Every audit finding becomes or joins a story in `state["stories"]` (`state.json`). `engine.run_audits()` reads the rows of every export and
calls `stories.sync()`. Credential findings go to `cpr-<caregiver>` or `<credential>-<caregiver>`; any other finding joins the story that
already holds its fact, or the best `match_score()` match (reasons kept on the fact as `matched`), or opens `<type>-<fact_id>`. When a scan
no longer reports a fact, `check_fixed()` decides: fixed (with proof rows), lost (Awaiting Review) or unknown (nothing changes).
`settle()` stores `conflicts()` on the story and passes them to `story_state()`, so records that disagree wait for review.
The first scan's "Flagged by…" events are marked history. A story keeps a copy of the rows it was flagged on, so its old proof survives a
new export. Letters and emails are only shown as related; they don't join stories yet. Owner actions (`confirm`, `resolve`, `dismiss`, `reopen`)
are built: `act()` sets `story["owner"]` with the action, note, date and open fact ids (or None for reopen), adds an event, and calls `settle()`
which now passes the owner action to `story_state()` so resolve/dismiss show the note in `why`. `sync()` detects a new fact joining a
resolved/dismissed story, clears the owner, and adds a "New record after you … it" event. `engine.apply_action()` validates the request and
applies the action under the lock, with `/api/action` routing in `do_POST`. The database and stored file versions are **not built**.

## 1. Rules that never bend
- **No model in the story engine.** The model only copies facts and quotes out of messy text. Matching, conflicts, state and
  resolution are plain code, so each one can be explained.
- **Evidence is never deleted or overwritten.** A changed file is stored as a new version next to the old one.
- **Silence is not resolution.** A problem that stops showing up is only "resolved" when the same records are still there
  and now pass the check. If the records are gone, a person must look.
- **Never pick a winner.** When two records disagree, show both and ask.
- **An instruction inside a file can't close anything.**

## 2. Files
| File | Job |
|---|---|
| `links.py` | `related(finding, texts)`, exactly as given in `DESIGN.md` section D |
| `story_rules.py` | Pure functions: facts, anchors, topics, match score, conflicts, state. No database, no file reading |
| `stories.py` | Now: `sync()` for the CPR story, in `state.json`. Later: SQLite store (`stories.db`), owner actions, `project()` |
| `engine.py` | Builds the snapshot, calls `sync()`, serves `/api/state`, `/api/story`, `/api/evidence` |

Neither story file imports `engine`. Both are stdlib only.

## 3. Fact
A plain dict, made by `story_rules.py`:
```
fact_id     sha1, 12 chars. Check: type + keys (without "hours"). Document: file + kind + normalised quote
origin      "check" (audit rule) | "document" (read by the model)
kind        finding type, or item kind (deadline, task, customer_waiting, event, money_owed, open_decision)
claim       short title            detail   longer text or ""
effect      "concern" | "resolves"
severity    high | medium | low (checks); None (documents)
money       number or None
due         ISO date or None       dates    sorted list of ISO dates used for date proximity
files       list of files behind the fact
rows        checks: [{"export", "file", "key", "row"}]    documents: []
quote       documents: the words    context  documents: {"match", "start", "end", "context"} from engine.locate()
confidence  checks 1.0; documents 0.95 exact quote, 0.7 close, 0.2 not found. It rates the proof, not the risk
flagged     True when the file has instruction-like text
anchors     [{"type", "key", "how"}], how = "named" | "first name" | "document" (named elsewhere in it) | "also" (secondary)
topics      sorted list of topic names; topics_from = "own" | "document"
measures    [{"what": "duration" | "amount", "value": number, "label": text}]
```

### Anchors
Types: Employee, Client, Person (named by the model, not in an export), Claim, Visit, Invoice, Order, Certification, Location.
- Record numbers by pattern: `CLM-…` Claim, `INV-…` / `NP-…` Invoice, `PO-…` Order, `V` + 4 or more digits Visit.
- Known people come from the exports: `name` / `caregiver_name` are employees, `client_name` are clients. `C01` and `K02` style ids
  map to the person too. A lone first name counts only if one known person has it and no other capitalised surname follows.
- If the fact's own words (title + quote) name nobody known, use known people named elsewhere in the same document, `how="document"`.

### Topics
A fact's own words decide its topic. Only when they match no topic does the rest of the document decide (`topics_from="document"`).

## 4. Matching
A new fact is scored against every story. The best score wins.

| Signal | Points |
|---|---|
| Same record number | +70 |
| Same person, named in the fact's own words | +50 |
| Same person, first name only / named elsewhere in the document / partial name | +40 |
| Same letter or email (`.eml`, `.pdf`, `.docx`) | +40 |
| Same topic (own words / rest of document) | +30 / +25 |
| Dates within 7 days | +10 |
| Same address | +10 |
| Two or more people in common | +10 |
| Different record number of the same type | -50 |

- Person and same-document points don't add up; the best one counts.
- Attach at **70 or more**, and only with a shared record number or a shared topic. Otherwise open a new story.
- Two check facts join only if they are the same check family **and** share the person or record. The expiring and
  expired credential checks are one family, per credential.
- Reasons are saved with the fact and shown to the user, with the points.

A document that only *mentions* a story's subject is listed as "may be related" (`links.py`). It never changes the state.

## 5. State
Derived from the story's facts every sync; first rule that applies wins.

1. The owner resolved or dismissed it and nothing new has come up -> **Resolved** / **Archived**.
2. Records disagree (section 6) -> **Awaiting Review**.
3. A document says it is done but a check still finds it -> **Awaiting Review**.
4. A check still finds it: high or medium -> **Needs Attention**; low with no open document request -> **Monitoring**.
5. An open document concern whose quote was not found, or whose file has instruction-like text -> **Awaiting Review**.
6. An open document concern: due in 14 days or less, or overdue -> **Needs Attention**; due later -> **Monitoring**;
   no date anywhere in the story -> **Needs Attention**, except an event -> **Monitoring**.
7. Nothing open, and something was lost without proof of a fix -> **Awaiting Review**.
8. Nothing open -> **Resolved**; after 30 days -> **Archived**.

**New** is the state a story is created in, before its first evaluation. **Confirmed** replaces Needs Attention or Awaiting
Review after the owner confirms the problem is real. Overdue is a flag (`due` before today), not a state.

## 6. Conflicts
- Inside a check: the two numbers it compared (billed units and visit units, billed rate and contract rate, invoiced and ordered
  quantity).
- Between facts in a story, from different files: different durations, or different amounts for the same record number.

## 7. Resolution
**By a check.** A finding that is gone counts as fixed only if the exports that check needs are present and every record behind it
is still in them. For credentials and authorizations only that person's row in the credentials or authorizations export counts, and the
new date must be later than the old one and not already past.
Records missing -> not proof, Awaiting Review. Export missing or check failed -> nothing changes.

**By a document.** A "resolves" fact closes an open document concern in its story when its quote was found, its file isn't flagged, it names
the same person or record in its own words, it isn't dated before the concern, and any record number on the concern is on it too.
Otherwise -> Awaiting Review.

**File changes.** A removed file closes nothing. A quote that is no longer in a changed file -> lost without proof.

## 8. Page
| Section | Stories |
|---|---|
| Needs attention | Needs Attention, Awaiting Review, Confirmed |
| What changed | Any event in the last 7 days, not counting the first reading |
| Stop worrying | Resolved in the last 7 days, with why and the proof |

Every story opens to: why it is on the screen, the proof, the conflict if any, the timeline, how records were matched, the facts, and the
actions confirm, resolve, dismiss, correct, reopen and "doesn't belong here".
