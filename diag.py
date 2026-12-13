"""Time one extraction call and show what the model actually generated.

    python3 diag.py "watched/2026-12-01 Northstar statement.csv"
    python3 diag.py "watched/2026-12-01 Northstar statement.csv" --cap 800   # with an output cap

Prints Ollama's own counters: prompt tokens, output tokens, seconds, tokens/second,
and the end of the raw output (to spot runaway whitespace or repeated items).
"""

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--cap", type=int, default=0, help="num_predict: stop after this many output tokens")
a = ap.parse_args()

os.environ.setdefault("SPIKE_TODAY", "2026-12-02")
os.environ.setdefault("SPIKE_BUSINESS", "Acme Plumbing, a two-van plumbing company")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import engine

path = pathlib.Path(a.file)
text = path.read_text(errors="replace")
body = {
    "model": engine.MODEL,
    "messages": [{"role": "system", "content": engine.EXTRACT_SYSTEM},
                 {"role": "user", "content": f"File: {path.name}\n\n{text[:12000]}"}],
    "format": engine.ITEM_SCHEMA, "stream": False,
    "options": {"num_ctx": 8192, "temperature": 0, **({"num_predict": a.cap} if a.cap else {})},
}
t = time.time()
req = urllib.request.Request(engine.OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=900) as r:
    res = json.loads(r.read())
wall = time.time() - t
out = res["message"]["content"]
ns = 1e9
print(f"wall time        {wall:7.1f} s")
print(f"model load       {res.get('load_duration', 0) / ns:7.1f} s")
print(f"prompt           {res.get('prompt_eval_count', 0):7} tokens in {res.get('prompt_eval_duration', 0) / ns:.1f} s")
gen, gs = res.get("eval_count", 0), res.get("eval_duration", 1) / ns
print(f"output           {gen:7} tokens in {gs:.1f} s  ({gen / gs:.0f} tokens/s)")
print(f"stopped because  {res.get('done_reason')}")
print(f"output chars     {len(out):7}  (whitespace: {sum(c.isspace() for c in out)})")
try:
    items = json.loads(out)["items"]
    print(f"parsed           {len(items)} items: " + "; ".join(i['title'] for i in items[:6]))
except Exception as e:
    print(f"parsed           FAILED ({e})")
print("--- last 300 chars of raw output ---")
print(repr(out[-300:]))
