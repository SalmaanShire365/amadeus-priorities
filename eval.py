"""Accuracy harness for the spike's extract step.

Runs engine.extract on every labelled file and scores it against hand-written
labels: recall, precision, due-date accuracy, made-up quotes, seconds per file.

Layout (next to engine.py):
  evals/docs/<anything>            the files to read (txt, md, csv, images)
  evals/labels/<same name>.json    what a careful person would list, e.g.
    {"today": "2026-10-26",
     "items": [{"title": "Order 600 gift boxes", "kind": "task",
                "due": "2026-10-31", "status": "open"}]}

Usage:
  python3 eval.py                       # run the model, print the scorecard
  python3 eval.py --model qwen2.5:7b    # compare another model
  python3 eval.py --save runs/base.json # keep predictions to compare later
  python3 eval.py --from runs/base.json # rescore saved predictions, no model calls
"""

import argparse
import json
import os
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).parent
DOCS = HERE / "evals" / "docs"
LABELS = HERE / "evals" / "labels"
STOP = {"the", "a", "an", "to", "for", "of", "and", "on", "in", "by", "with", "from", "at", "re"}


def words(s):
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOP}


def title_sim(a, b):
    wa, wb = words(a), words(b)
    return len(wa & wb) / max(1, min(len(wa), len(wb)))


GENERIC = {"van", "1", "2", "pay", "invoice", "call", "send", "get", "make", "sure", "done", "order", "quote",
           "customer", "item", "task", "by", "before", "after", "today", "tomorrow"}


def pair_score(g, p):
    """Title overlap on specific words, plus a bonus for the same due date and kind.
    Generic words ("van 2", "pay", "invoice") alone can't make a match."""
    wg, wp = words(g["title"]) - GENERIC, words(p["title"]) - GENERIC
    sim = len(wg & wp) / max(1, min(len(wg), len(wp))) if wg and wp else 0.0
    same_due = bool(g.get("due")) and g.get("due") == p.get("due")
    return sim + (0.3 if same_due else 0) + (0.1 if g["kind"] == p["kind"] else 0)


def match(gold, pred, min_sim=0.5):
    """Greedy one-to-one pairing; see pair_score."""
    pairs = sorted(((pair_score(g, p), gi, pi)
                    for gi, g in enumerate(gold) for pi, p in enumerate(pred)), reverse=True)
    used_g, used_p, out = set(), set(), []
    for score, gi, pi in pairs:
        if score < min_sim or gi in used_g or pi in used_p:
            continue
        used_g.add(gi)
        used_p.add(pi)
        out.append((gi, pi))
    return out


def quote_in_text(quote, text):
    norm = lambda s: " ".join(re.findall(r"[a-z0-9$.,]+", s.lower()))
    q = norm(quote)
    return bool(q) and q in norm(text)


def label_for(doc):
    return LABELS / (doc.relative_to(DOCS).as_posix().replace("/", "__") + ".json")


def run_model(docs, model, today):
    """Import the engine with the right model and date, then extract each file."""
    os.environ["SPIKE_MODEL"] = model
    os.environ["SPIKE_TODAY"] = today
    sys.path.insert(0, str(HERE))
    import engine  # prompts are built at import time, so set env first
    preds = {}
    for doc in docs:
        rel = doc.relative_to(DOCS).as_posix()
        t = time.time()
        try:
            items, note, meta = engine.extract(doc, rel)
        except Exception as e:  # a timeout is a result too
            items, note, meta = [], f"error: {e}", {}
        preds[rel] = {"items": items, "note": note, "secs": round(time.time() - t, 1),
                      "text": meta.get("text")}
        print(f"  {rel}: {len(items)} items in {preds[rel]['secs']}s" + (f" ({note})" if note else ""), flush=True)
    return preds


def score(docs, preds):
    tot = {"gold": 0, "pred": 0, "hit": 0, "due_ok": 0, "due_n": 0, "status_ok": 0, "fake_quote": 0, "secs": 0.0,
           "hit_verified": 0}
    by_kind, rows = {}, []
    for doc in docs:
        rel = doc.relative_to(DOCS).as_posix()
        gold = json.loads(label_for(doc).read_text())["items"]
        p = preds.get(rel, {"items": [], "secs": 0})
        pred = p["items"]
        text = p.get("text") or (doc.read_text(errors="replace") if doc.suffix.lower() in {".txt", ".md", ".csv"} else "")
        pairs = match(gold, pred)
        fakes = [it for it in pred if text and not quote_in_text(it.get("evidence", ""), text)]
        fake = len(fakes)
        due_ok = sum(1 for gi, pi in pairs if gold[gi].get("due") == pred[pi].get("due"))
        status_ok = sum(1 for gi, pi in pairs if gold[gi].get("status", "open") == pred[pi].get("status"))
        tot["gold"] += len(gold); tot["pred"] += len(pred); tot["hit"] += len(pairs)
        tot["due_ok"] += due_ok; tot["due_n"] += len(pairs); tot["status_ok"] += status_ok
        tot["fake_quote"] += fake; tot["secs"] += p.get("secs", 0)
        tot["hit_verified"] += sum(1 for _, pi in pairs if not any(pred[pi] is f for f in fakes))
        for g in gold:
            by_kind.setdefault(g["kind"], [0, 0])[0] += 1
        for gi, _ in pairs:
            by_kind[gold[gi]["kind"]][1] += 1
        missed = [gold[i]["title"] for i in range(len(gold)) if i not in {g for g, _ in pairs}]
        extra = [pred[i]["title"] for i in range(len(pred)) if i not in {q for _, q in pairs}]
        detail = {"pairs": [(gold[gi], pred[pi]) for gi, pi in pairs], "fakes": fakes}
        rows.append((rel, len(gold), len(pred), len(pairs), due_ok, fake, p.get("secs", 0), missed, extra, detail))
    return tot, by_kind, rows


def pct(a, b):
    return f"{100 * a / b:5.1f}%" if b else "   n/a"


def report(tot, by_kind, rows, verbose):
    print("\nPer file                         gold pred  hit  due  fake   secs")
    for rel, g, p, h, d, f, s, missed, extra, detail in rows:
        print(f"  {rel[:30]:30} {g:4} {p:4} {h:4} {d:4} {f:5} {s:6.1f}")
        if verbose:
            for gi, pi in detail["pairs"]:
                ok = "ok " if gi.get("due") == pi.get("due") else "BAD"
                st = "" if gi.get("status", "open") == pi.get("status") else f"  status {pi.get('status')} (want {gi.get('status', 'open')})"
                print(f"      matched: {gi['title']}  <-  {pi['title']}")
                print(f"               due {ok} want {gi.get('due')} got {pi.get('due')}{st}")
            for it in detail["fakes"]:
                print(f"      quote not in file: \"{(it.get('evidence') or '')[:70]}\"  ({it['title']})")
            for m in missed:
                print(f"      missed: {m}")
            for x in extra:
                print(f"      extra:  {x}")
    n = len(rows)
    print("\nScorecard                      result   POC target")
    print(f"  Recall (real items found)    {pct(tot['hit'], tot['gold'])}   >= 85%")
    print(f"  Precision (found are real)   {pct(tot['hit'], tot['pred'])}   >= 90%")
    print(f"    counting verified quotes   {pct(tot['hit_verified'], tot['pred'] - tot['fake_quote'])}   (items whose quote is in the file)")
    print(f"  Due date right (matched)     {pct(tot['due_ok'], tot['due_n'])}   >= 95%")
    print(f"  Status right (matched)       {pct(tot['status_ok'], tot['due_n'])}")
    print(f"  Quotes not in file           {tot['fake_quote']:6}   0 shown as trusted")
    print(f"  Seconds per file             {tot['secs'] / max(1, n):6.1f}   <= 30")
    print("\nRecall by kind")
    for k, (g, h) in sorted(by_kind.items()):
        print(f"  {k:18} {pct(h, g)}  ({h}/{g})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("SPIKE_MODEL", "qwen2.5:3b"))
    ap.add_argument("--save", help="write predictions to this JSON file")
    ap.add_argument("--from", dest="src", help="score saved predictions instead of calling the model")
    ap.add_argument("-v", "--verbose", action="store_true", help="list missed and extra items")
    a = ap.parse_args()

    docs = sorted(p for p in DOCS.rglob("*") if p.is_file() and label_for(p).exists())
    unlabelled = sorted(p for p in DOCS.rglob("*") if p.is_file() and not label_for(p).exists())
    if unlabelled:
        print(f"skipping {len(unlabelled)} file(s) with no label, e.g. {unlabelled[0].relative_to(DOCS)}")
    if not docs:
        sys.exit(f"no labelled files: put files in {DOCS} and labels in {LABELS}")

    if a.src:
        preds = json.loads(pathlib.Path(a.src).read_text())["preds"]
    else:
        todays = {json.loads(label_for(d).read_text()).get("today") for d in docs}
        if len(todays) > 1:
            sys.exit(f"labels use different 'today' values {sorted(map(str, todays))}; run one date at a time")
        today = todays.pop() or time.strftime("%Y-%m-%d")
        print(f"extracting {len(docs)} files with {a.model}, today = {today}")
        preds = run_model(docs, a.model, today)
        if a.save:
            out = pathlib.Path(a.save)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"model": a.model, "today": today, "preds": preds}, indent=1))
            print(f"saved predictions to {out}")
    report(*score(docs, preds), a.verbose)


if __name__ == "__main__":
    main()
