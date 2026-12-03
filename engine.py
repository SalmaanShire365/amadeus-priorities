"""THROWAWAY SPIKE: local deadline-and-priority engine over a watched folder.

Watches a folder, has a local Ollama model pull dated items out of each file,
runs one reconcile pass over everything (merge, mark done, rank), and serves
a product-style page at http://127.0.0.1:8765. Stdlib only.
"""

import datetime as dt
import os
import hashlib
import json
import pathlib
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).parent
WATCHED = HERE / "watched"
STATE = HERE / "state.json"
OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = os.environ.get("SPIKE_MODEL", "qwen2.5:3b")
# Your business, in a few words, e.g. "Acme Plumbing, a two-van plumbing company". Used in every prompt.
BUSINESS = os.environ.get("SPIKE_BUSINESS", "a small business")
# Real date by default. For the Quill & Kettle sample (October 2026) run with SPIKE_TODAY=2026-10-26.
TODAY = dt.date.fromisoformat(os.environ["SPIKE_TODAY"]) if os.environ.get("SPIKE_TODAY") else dt.date.today()
TEXT_EXT = {".txt", ".md", ".csv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}
VISION_MODEL = os.environ.get("SPIKE_VISION", "granite3.2-vision:2b")
OCR_MIN_CONF = 80  # below this mean word confidence, Tesseract hands the page to the vision model

lock = threading.Lock()
state = {"files": {}, "items": [], "status": "starting", "log": [], "reconciled_at": None}


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with lock:
        state["log"] = (state["log"] + [line])[-40:]


def chat(system, user, schema):
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "format": schema,
        "stream": False,
        "options": {"num_ctx": 8192, "temperature": 0},
    }
    if MODEL.startswith("qwen3"):
        body["think"] = False
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(json.loads(r.read())["message"]["content"])


VISION_PROMPT = ("Transcribe every piece of text in this image exactly as written, line by line, top to bottom. "
                 "Keep numbers, dates and amounts exactly. Don't describe the image, don't summarise, don't add anything.")


def image_b64(path, max_side=1280):
    """Downscale so a CPU vision model isn't fed millions of pixels."""
    import base64
    import io
    try:
        from PIL import Image
    except ImportError:
        return base64.b64encode(path.read_bytes()).decode()
    img = Image.open(path).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def vision_read(path, model=None):
    model = model or VISION_MODEL
    body = {"model": model, "stream": False, "options": {"num_ctx": 4096, "temperature": 0},
            "messages": [{"role": "user", "content": VISION_PROMPT, "images": [image_b64(path)]}]}
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())["message"]["content"].strip()


def tesseract_read(path):
    """Text by line plus mean word confidence (0-100), or None when Tesseract isn't installed."""
    import shutil
    import subprocess
    if not shutil.which("tesseract"):
        return None
    tsv = subprocess.run(["tesseract", str(path), "stdout", "tsv"], capture_output=True, text=True, timeout=300).stdout
    lines, confs = {}, []
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or not c[11].strip() or float(c[10]) < 0:
            continue
        confs.append(float(c[10]))
        lines.setdefault((int(c[2]), int(c[3]), int(c[4])), []).append(c[11])
    text = "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))
    return {"text": text, "conf": round(sum(confs) / len(confs), 1) if confs else 0.0, "words": len(confs)}


def read_image(path):
    """Tesseract first (fast, CPU); the vision model when Tesseract is missing or unsure."""
    meta = {"kind": "image"}
    t0 = time.time()
    ocr = tesseract_read(path)
    if ocr:
        meta["tesseract"] = {**ocr, "secs": round(time.time() - t0, 1)}
    if ocr and ocr["conf"] >= OCR_MIN_CONF and ocr["words"] >= 8:
        meta["reader"] = f"Tesseract ({ocr['conf']:.0f}% confidence)"
        return ocr["text"], meta
    why = "Tesseract not installed" if not ocr else f"Tesseract only {ocr['conf']:.0f}% sure"
    log(f"  {why}; asking {VISION_MODEL}")
    t1 = time.time()
    text = vision_read(path)
    meta["vision"] = {"model": VISION_MODEL, "text": text, "secs": round(time.time() - t1, 1)}
    meta["reader"] = f"{VISION_MODEL} ({why})"
    return text, meta


ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "kind": {"enum": ["deadline", "task", "customer_waiting", "event", "money_owed", "open_decision"]},
                    "due": {"type": ["string", "null"]},
                    "owner": {"type": ["string", "null"]},
                    "status": {"enum": ["open", "done"]},
                    "evidence": {"type": "string"},
                },
                "required": ["title", "kind", "due", "owner", "status", "evidence"],
            },
        }
    },
    "required": ["items"],
}

EXTRACT_SYSTEM = f"""You read one business file for {BUSINESS}.
Today is {TODAY:%A %d %B %Y}. List everything in the file that needs someone to act or that has a date:
deadlines, action items, customers waiting for a reply, upcoming events, money owed to someone, and
questions nobody has decided yet.

For each item:
- title: short, plain, starts with a verb when it is an action ("Order 600 gift boxes").
- kind: deadline, task, customer_waiting, event, money_owed or open_decision.
- due: YYYY-MM-DD if the file gives or clearly implies a date, else null. Work out weekdays like
  "this Saturday" from the file's own date.
- owner: the person responsible, or null.
- status: done only if this same file says it happened.
- evidence: the exact words from the file this comes from.
Only list what the file says. A policy document with no dated actions gives an empty list."""

RECONCILE_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ids": {"type": "array", "items": {"type": "integer"}},
                    "title": {"type": "string"},
                    "status": {"enum": ["open", "done"]},
                    "priority": {"enum": ["urgent", "high", "normal", "low"]},
                    "why": {"type": "string"},
                },
                "required": ["ids", "title", "status", "priority", "why"],
            },
        }
    },
    "required": ["items"],
}

RECONCILE_SYSTEM = f"""You are the priority engine for {BUSINESS}.
Today is {TODAY:%A %d %B %Y}. You get every item found in the shop's files, each with an id.

Return one entry per real-world item:
- ids: every input id that is the same thing (merge duplicates found in different files).
- title: the clearest title.
- status: done if any file shows it happened (a later meeting, an expense line, a confirmation).
- priority: urgent (an angry customer, money or a launch at risk this week), high (due within
  7 days or blocking something), normal, low.
- why: one short sentence the owner would understand, naming the file that shows it.
Every input id must appear in exactly one entry."""


def file_hash(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def extract(path, rel):
    """Returns (items, note, meta). meta carries the transcript for scans and photos."""
    ext = path.suffix.lower()
    meta = {}
    if ext in TEXT_EXT:
        text = path.read_text(errors="replace")
        header = f"File: {rel}"
    elif ext in IMAGE_EXT:
        text, meta = read_image(path)
        meta["text"] = text
        header = (f"File: {rel}\nThis is a transcript of a scanned or photographed page, read by "
                  f"{meta['reader']}. It may contain reading errors.")
    else:
        return [], f"can't read {ext} yet", meta
    out = chat(EXTRACT_SYSTEM, f"{header}\n\n{text[:12000]}", ITEM_SCHEMA)
    for it in out["items"]:
        it["source"] = rel
    return out["items"], None, meta


def reconcile():
    with lock:
        raw = [dict(it) for f in state["files"].values() for it in f["items"]]
    for i, it in enumerate(raw):
        it["id"] = i
    if not raw:
        with lock:
            state["items"] = []
        return
    log(f"reconciling {len(raw)} items with {MODEL}")
    brief = [{k: it[k] for k in ("id", "title", "kind", "due", "owner", "status", "source", "evidence")} for it in raw]
    out = chat(RECONCILE_SYSTEM, json.dumps(brief, indent=1), RECONCILE_SCHEMA)
    merged, seen = [], set()
    for e in out["items"]:
        ids = [i for i in e["ids"] if 0 <= i < len(raw) and i not in seen]
        if not ids:
            continue
        seen.update(ids)
        parts = [raw[i] for i in ids]
        dues = sorted(p["due"] for p in parts if valid_date(p["due"]))
        merged.append({
            "title": e["title"], "status": e["status"], "priority": e["priority"], "why": e["why"],
            "kind": parts[0]["kind"], "owner": next((p["owner"] for p in parts if p["owner"]), None),
            "due": dues[0] if dues else None,
            "sources": [{"file": p["source"], "evidence": p["evidence"], "due": p["due"] if valid_date(p["due"]) else None} for p in parts],
        })
    for i, it in enumerate(raw):  # anything the model dropped stays visible
        if i not in seen:
            merged.append({"title": it["title"], "status": it["status"], "priority": "normal",
                           "why": "Not ranked by the model.", "kind": it["kind"], "owner": it["owner"],
                           "due": it["due"] if valid_date(it["due"]) else None,
                           "sources": [{"file": it["source"], "evidence": it["evidence"], "due": it["due"] if valid_date(it["due"]) else None}]})
    for m in merged:  # date maths in code, not the model
        m["days"] = (dt.date.fromisoformat(m["due"]) - TODAY).days if m["due"] else None
    with lock:
        state["items"] = merged
        state["reconciled_at"] = time.strftime("%H:%M:%S")


import re

WORD = re.compile(r"[a-z0-9$.,]+")
RELATIVE_DATE = re.compile(
    r"\b(mon|tues|wednes|thurs|fri|satur|sun)day\b|\btomorrow\b|\bnext week\b|\bthis week\b|\bby then\b"
    r"|\b\d{1,2} (jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w* \d{1,2}\b",
    re.I)
DONE_WORDS = re.compile(r"\b(placed|done|arrived|works|is live|approved|decided|paid|ordered|sent|confirmed|caught up)\b", re.I)


def norm(s):
    return " ".join(WORD.findall(s.lower()))


def file_path_for(key):
    p = pathlib.Path(key)
    return p if p.is_absolute() else WATCHED / key


def locate(key, evidence):
    """Find the quoted words in the file: exact, close (most words on a line), or missing."""
    try:
        cached = state["files"].get(key, {}).get("text")  # transcript of a scan or photo
        lines = (cached if cached is not None else file_path_for(key).read_text(errors="replace")).splitlines()
    except OSError:
        return {"match": "file gone", "start": None, "end": None, "context": []}
    ev = norm(evidence)
    hit = None
    if ev:
        for w in range(1, 5):
            for s in range(len(lines)):
                if ev in norm(" ".join(lines[s:s + w])):
                    hit = ("exact", s, s + w - 1)
                    break
            if hit:
                break
    if not hit and ev:
        want = set(ev.split())
        best, bs = 0.0, None
        for s in range(len(lines)):
            got = set(norm(lines[s]).split())
            score = len(want & got) / len(want) if want else 0
            if score > best:
                best, bs = score, s
        if bs is not None and best >= 0.6:
            hit = ("close", bs, bs)
    if not hit:
        return {"match": "missing", "start": None, "end": None,
                "context": [[i + 1, l] for i, l in enumerate(lines[:6])]}
    kind, s, e = hit
    lo, hi = max(0, s - 2), min(len(lines), e + 3)
    return {"match": kind, "start": s + 1, "end": e + 1,
            "context": [[i + 1, lines[i]] for i in range(lo, hi)]}


def annotate(items):
    """Point every source at its lines and flag discrepancies. Rules in code, not the model."""
    out = []
    for it in items:
        it = json.loads(json.dumps(it))
        issues = []
        for src in it["sources"]:
            src.update(locate(src["file"], src["evidence"]))
            if src["match"] == "missing":
                issues.append({"code": "quote", "label": "Quote not in file",
                               "detail": f"The words the model quoted aren't in {src['file']}. It may have made them up."})
        dues = {s.get("due") for s in it["sources"] if s.get("due")}
        if len(dues) > 1:
            issues.append({"code": "dates", "label": "Dates disagree", "detail": "Sources give different dates: " + ", ".join(sorted(dues))})
        if not it["due"] and any(RELATIVE_DATE.search(s["evidence"]) for s in it["sources"]):
            issues.append({"code": "nodate", "label": "Date not worked out",
                           "detail": "The source mentions a day or date, but no due date was set."})
        if it["status"] == "done":
            if it["kind"] == "customer_waiting":
                issues.append({"code": "done", "label": "Customer marked done",
                               "detail": "A customer waiting counts as done only once a reply exists. None was found."})
            elif not any(DONE_WORDS.search(s["evidence"]) for s in it["sources"]):
                issues.append({"code": "done", "label": "Done without proof",
                               "detail": "Marked done, but no source line says it happened."})
        if len(it["sources"]) > 3 or ";" in it["title"]:
            issues.append({"code": "merge", "label": "Possibly over-merged",
                           "detail": f"{len(it['sources'])} source lines were folded into one item. Some may be separate tasks."})
        if it["why"] == "Not ranked by the model.":
            issues.append({"code": "unranked", "label": "Not ranked", "detail": "The ranking pass skipped this item; it got 'normal' by default."})
        it["issues"] = issues
        out.append(it)
    return out


def valid_date(s):
    try:
        dt.date.fromisoformat(s)
        return True
    except (TypeError, ValueError):
        return False


def watched_files():
    """Key is the path relative to the default folder, or the full path for added folders."""
    with lock:
        roots = list(state.get("roots", []))
    found = {}
    for root in [WATCHED] + [pathlib.Path(r) for r in roots]:
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts):
                found[str(p.relative_to(WATCHED)) if root == WATCHED else str(p)] = p
    return found


def scan_once():
    changed = False
    present = watched_files()
    with lock:
        known = dict(state["files"])
    for rel in set(known) - set(present):
        log(f"removed {rel}")
        with lock:
            state["files"].pop(rel, None)
        changed = True
    for rel, p in sorted(present.items()):
        h = file_hash(p)
        if known.get(rel, {}).get("hash") == h:
            continue
        with lock:
            state["status"] = f"reading {rel}"
        log(f"reading {rel}")
        t = time.time()
        try:
            items, note, meta = extract(p, rel)
        except Exception as e:  # spike: surface, keep going
            items, note, meta = [], f"error: {e}", {}
        log(f"  {len(items)} items in {time.time() - t:.1f}s" + (f" ({note})" if note else ""))
        with lock:
            state["files"][rel] = {"hash": h, "items": items, "note": note, **meta}
        changed = True
    if changed:
        with lock:
            state["status"] = "ranking"
        t = time.time()
        try:
            reconcile()
            log(f"  ranked in {time.time() - t:.1f}s")
        except Exception as e:
            log(f"reconcile error: {e}")
        STATE.write_text(json.dumps(state, indent=1))
    with lock:
        state["status"] = "watching"


def watcher():
    while True:
        scan_once()
        time.sleep(5)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/api/state"):
            with lock:
                body = json.dumps({**state, "items": annotate(state["items"]), "today": TODAY.isoformat(), "model": MODEL, "business": BUSINESS,
                                   "watched": str(WATCHED), "roots": state.get("roots", [])}).encode()
            ctype = "application/json"
        elif self.path.startswith("/api/file?"):
            key = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("key", [""])[0]
            with lock:
                known = key in state["files"]
            if not known:  # only files the engine already watches
                return self.send_error(404)
            body = file_path_for(key).read_bytes()
            ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(
                pathlib.Path(key).suffix.lower(), "application/octet-stream")
        elif self.path in ("/", "/index.html"):
            body, ctype = (HERE / "index.html").read_bytes(), "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.reply(200, body, ctype)

    def reply(self, code, body, ctype="application/json"):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if url.path == "/api/upload":
            # name may carry a folder path from a folder pick; keep it, but confine it to watched/added/
            name = urllib.parse.parse_qs(url.query).get("name", [""])[0]
            parts = [p for p in pathlib.PurePosixPath(name).parts if p not in ("", ".", "..", "/")]
            if not parts:
                return self.reply(400, {"error": "no file name"})
            dest = WATCHED.joinpath("added", *parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            log(f"added {dest.relative_to(WATCHED)} from the browser")
            return self.reply(200, {"saved": str(dest.relative_to(WATCHED))})
        if url.path == "/api/folders":
            req = json.loads(data or b"{}")
            folder = pathlib.Path(str(req.get("path", "")).strip()).expanduser()
            with lock:
                roots = state.setdefault("roots", [])
                if req.get("remove"):
                    if str(folder) in roots:
                        roots.remove(str(folder))
                        log(f"stopped watching {folder}")
                    return self.reply(200, {"roots": roots})
                if not folder.is_absolute() or not folder.is_dir():
                    return self.reply(400, {"error": f"not a folder on this computer: {folder}"})
                if str(folder) not in roots:
                    roots.append(str(folder))
            log(f"watching {folder}")
            return self.reply(200, {"roots": roots})
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    if STATE.exists() and "--fresh" not in sys.argv:
        state.update(json.loads(STATE.read_text()))
    threading.Thread(target=watcher, daemon=True).start()
    log("serving http://127.0.0.1:8765")
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
