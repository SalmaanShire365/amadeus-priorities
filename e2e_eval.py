"""End-to-end evaluation of the Clearview engine against Larkspur labels.

Copies the Larkspur watched folder to a temp directory, runs the engine
(export scan → extract → reconcile → audit → stories → links), then scores
the results against samples/larkspur-home-care/labels.json.

Usage:
  python3 e2e_eval.py                         # one run, prints a scorecard
  python3 e2e_eval.py --runs 3                # three runs, prints each + average
  python3 e2e_eval.py --json out.json         # write scores to out.json
  python3 e2e_eval.py --runs 3 --json out.json
"""

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE / "samples" / "larkspur-home-care"
LABELS_PATH = ROOT / "labels.json"
WATCHED_SRC = ROOT / "watched"

# Import engine after we're ready — env vars are set before import.
os.environ.setdefault("SPIKE_BUSINESS", "Larkspur Home Care, a home care agency")
os.environ.setdefault("SPIKE_TODAY", "2026-12-14")
sys.path.insert(0, str(HERE))
import engine  # noqa: E402


def _copy_to_temp():
    """Copy the Larkspur watched folder to a temp dir. Return (watched_path, state_path, tmp_root)."""
    if os.environ.get("E2E_TMP_DIR"):
        tmp_root = pathlib.Path(os.environ["E2E_TMP_DIR"])
        if tmp_root.exists():
            shutil.rmtree(tmp_root)
        tmp_root.mkdir(parents=True)
    else:
        tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="clearview_e2e_"))
    watched = tmp_root / "watched"
    shutil.copytree(WATCHED_SRC, watched)
    state = tmp_root / "state.json"
    return watched, state, tmp_root


def _run_once(watched, state_path):
    """Run the full engine pipeline once. Return state dict."""
    old_watched = engine.WATCHED
    old_state = engine.STATE
    old_today = engine.TODAY

    engine.WATCHED = watched
    engine.STATE = state_path
    engine.TODAY = datetime.date.fromisoformat("2026-12-14")

    # Reset state
    engine.state = {
        "files": {}, "items": [], "status": "starting", "log": [],
        "reconciled_at": None, "findings": [], "audit_sources": {},
        "audit_error": None, "stories": {},
    }
    engine.audited = None

    # Run audits (deterministic, no model)
    engine.run_audits()

    # Extract every file (model calls)
    for rel, p in sorted(engine.watched_files().items()):
        engine.log(f"reading {rel}")
        try:
            items, note, meta = ([], None, {"reader": "audit checks"}) if engine.is_export(rel) else engine.extract(p, rel)
            record = {"hash": engine.file_hash(p), "items": items, "note": note, **meta}
        except Exception:
            record = {"hash": None, "items": [], "note": f"read error", "text": None}
        with engine.lock:
            engine.state["files"][rel] = record

    # Reconcile (model call). A failure leaves items empty and is scored, like scan_once does.
    try:
        engine.reconcile()
    except Exception as e:
        engine.log(f"reconcile error: {e}")

    # Stories and links
    texts = {
        rel: f["text"] for rel, f in engine.state["files"].items()
        if f.get("text") and pathlib.Path(rel).suffix.lower() in (".eml", ".pdf", ".docx")
    }
    views = engine.story_views()

    # Save state so links/stories are written
    engine.save_state()

    result = dict(engine.state)
    result["_story_views"] = views  # extra for cross-link scoring

    # Restore globals
    engine.WATCHED = old_watched
    engine.STATE = old_state
    engine.TODAY = old_today

    return result


def _label_matches(label, finding):
    """A label matches a finding of the same type when every finding key appears in the label's evidence.

    Labels carry extra context (emails, amounts, dates) that the audit keys don't, so equality is too strict.
    """
    keys = finding.get("keys") or {}
    if label["type"] != finding.get("type") or not keys:
        return False
    evidence = label.get("evidence", {})
    return all(k in evidence and json.dumps(evidence[k], sort_keys=True, default=str) == json.dumps(v, sort_keys=True, default=str)
               for k, v in keys.items())


def _score_findings(state, labels):
    """Match state findings against labels.json findings by type+keys. Return (matched, total, extras)."""
    expected = labels["findings"]
    got = state["findings"]
    expected_ids = {f["id"]: f for f in expected}

    # Build lookup by finding_id (sha1 of type+keys)
    def finding_hash(f):
        return hashlib.sha1(
            f"{f['type']} {json.dumps(f.get('keys', {}), sort_keys=True, default=str)}".encode()
        ).hexdigest()[:12]

    got_ids = {}
    for f in got:
        hid = finding_hash(f)
        got_ids[hid] = f

    matched = 0
    matched_ids = set()
    for label in expected:
        for f in got:
            if _label_matches(label, f):
                matched += 1
                matched_ids.add(finding_hash(f))
                break

    extras = [f for f in got if finding_hash(f) not in matched_ids]
    return matched, len(expected), extras


def _score_deadlines(state, labels):
    """Check if deadline titles, source files, and due dates are captured. Return (matched, total)."""
    expected = labels["deadlines"]
    items = state["items"]
    matched = 0

    for dl in expected:
        for item in items:
            title_match = dl["title"].lower() in item["title"].lower() or item["title"].lower() in dl["title"].lower()
            source_match = False
            for src in item.get("sources", []):
                src_file = pathlib.Path(src.get("file", "")).name
                exp_file = pathlib.Path(dl["source"]).name
                if src_file == exp_file:
                    source_match = True
                    break
            due_match = False
            if dl.get("due"):
                for src in item.get("sources", []):
                    if src.get("due") == dl["due"]:
                        due_match = True
                        break
            # Model titles vary in wording; the due date is worked out in code, so it counts as well as the title.
            if source_match and (title_match or due_match):
                matched += 1
                break

    return matched, len(expected)


def _score_emails(state, labels):
    """Score email category classification. Return (matched, total)."""
    email_digest = labels.get("email_digest", {})
    expected = {}
    for cat, files in email_digest.items():
        if not isinstance(files, list):
            continue
        for f in files:
            expected[f] = cat

    matched = 0
    total = len(expected)

    for rel, exp_cat in expected.items():
        file_data = state["files"].get(rel, {})
        meta = file_data.get("email", {})
        if "error" in meta:
            continue
        got_cat = meta.get("category")
        if got_cat == exp_cat:
            matched += 1

    return matched, total


def _score_cross_links(state, labels):
    """Score cross-linking between findings and emails/letters. Return (matched, total)."""
    expected = labels.get("cross_links", [])
    views = state.get("_story_views", [])
    label_findings = {f["id"]: f for f in labels.get("findings", [])}

    # Story views carry the full finding dict; label ids (I2, I8) are resolved by type + keys.
    matched = 0
    for link in expected:
        label = label_findings.get(link["finding"])
        if not label:
            continue
        for view in views:
            if _label_matches(label, view.get("finding") or {}) and \
                    link["with"] in [r["file"] for r in view.get("related", [])]:
                matched += 1
                break

    return matched, len(expected)


def _score_quotes(state, labels):
    """Score whether email quotes can be located. Return (found, total)."""
    found = 0
    total = 0
    for rel, file_data in state["files"].items():
        email_meta = file_data.get("email", {})
        if "error" in email_meta or not email_meta:
            continue
        quote = email_meta.get("quote", "")
        if not quote:
            continue
        total += 1
        # Try to locate the quote
        try:
            loc = engine.locate(rel, quote)
            if loc["match"] != "missing":
                found += 1
        except Exception:
            pass
    return found, total


def score_run(state, labels):
    """Score a full run. Returns a dict of metrics."""
    findings, f_total, f_extras = _score_findings(state, labels)
    deadlines, d_total = _score_deadlines(state, labels)
    emails, e_total = _score_emails(state, labels)
    cross, c_total = _score_cross_links(state, labels)
    quotes_q, quotes_t = _score_quotes(state, labels)

    return {
        "findings": {"matched": findings, "total": f_total, "extras": len(f_extras)},
        "deadlines": {"matched": deadlines, "total": d_total},
        "emails": {"matched": emails, "total": e_total},
        "cross_links": {"matched": cross, "total": c_total},
        "quotes": {"found": quotes_q, "total": quotes_t},
    }


def print_scorecard(scores):
    """Print a formatted scorecard."""
    print("\n" + "=" * 50)
    print("  END-TO-END EVALUATION SCORECARD")
    print("=" * 50)

    def show(label, score, total):
        pct = f"{100 * score / total:5.1f}%" if total else "   n/a"
        print(f"  {label:35} {pct}  ({score}/{total})")

    show("Findings matched", scores["findings"]["matched"], scores["findings"]["total"])
    if scores["findings"]["extras"]:
        print(f"    Extra findings:              {scores['findings']['extras']:3d}")
    show("Deadlines found", scores["deadlines"]["matched"], scores["deadlines"]["total"])
    show("Email categories", scores["emails"]["matched"], scores["emails"]["total"])
    show("Cross links", scores["cross_links"]["matched"], scores["cross_links"]["total"])
    show("Quotes located", scores["quotes"]["found"], scores["quotes"]["total"])
    print("=" * 50)


def average_scores(score_list):
    """Average a list of score dicts."""
    avg = {}
    for key in score_list[0]:
        if isinstance(score_list[0][key], dict):
            avg[key] = {}
            for sub in score_list[0][key]:
                vals = [s[key][sub] for s in score_list]
                avg[key][sub] = sum(vals) / len(vals) if vals else 0
    return avg


def main():
    ap = argparse.ArgumentParser(description="End-to-end evaluation of Clearview engine")
    ap.add_argument("--runs", type=int, default=1, help="Number of times to repeat")
    ap.add_argument("--json", dest="output", help="Write scores to this JSON file")
    a = ap.parse_args()

    labels = json.loads(LABELS_PATH.read_text())

    problem = engine.model_problem()
    if problem:
        print(problem)
        sys.exit(2)

    if engine.BACKEND != "ollama":
        try:
            urllib.request.urlopen(f"{engine.LLM_URL}/models", timeout=5).close()
        except Exception as e:
            print(f"Model endpoint {engine.LLM_URL} is not reachable ({e}). Start llama-server or set AMADEUS_LLM_URL.")
            sys.exit(2)

    all_scores = []

    for run_i in range(a.runs):
        print(f"\nRun {run_i + 1}/{a.runs}")
        watched, state_path, tmp_root = _copy_to_temp()

        t0 = time.time()
        state = _run_once(watched, state_path)
        elapsed = round(time.time() - t0, 1)
        print(f"  Pipeline completed in {elapsed}s")
        print(f"  Files read: {len(state['files'])}")
        print(f"  Items: {len(state['items'])}")
        print(f"  Findings: {len(state['findings'])}")

        scores = score_run(state, labels)
        scores["elapsed"] = elapsed
        scores["files_read"] = len(state["files"])
        all_scores.append(scores)

        print_scorecard(scores)

        # Cleanup
        shutil.rmtree(tmp_root, ignore_errors=True)

    if a.runs > 1:
        avg = average_scores(all_scores)
        print("\n  AVERAGE ACROSS ALL RUNS")
        print_scorecard(avg)

    if a.output:
        pathlib.Path(a.output).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(a.output).write_text(json.dumps(all_scores, indent=2))
        print(f"\nScores written to {a.output}")

    # Exit code: findings < 12 or deadlines < 5 (use last run or average)
    final = all_scores[-1]
    if final["findings"]["matched"] < 12 or final["deadlines"]["matched"] < 5:
        sys.exit(1)


if __name__ == "__main__":
    main()
