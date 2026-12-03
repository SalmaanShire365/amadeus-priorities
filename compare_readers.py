"""THROWAWAY: run each test scan through each reader and score it on the facts that matter."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import engine  # noqa: E402  reuses tesseract_read / vision_read

DOCS = Path(__file__).parent / "testdocs"
# The facts a deadline engine has to get right from each page.
FACTS = {
    "maya-todo-scan.png": ["Hollenby", "Darjeeling", "6 Nov", "Pinnowick", "PP-2291", "30 Oct", "$120",
                           "3 Oct", "15 Nov", "Lena", "Reading Room", "29th", "hardware"],
    "pinnowick-invoice-scan.png": ["PP-2291", "22 Oct 2026", "Quill & Kettle", "600", "1,284.00", "21 Nov 2026",
                                   "PAID", "4417"],
    "hardware-receipt-photo.jpg": ["Brightwell", "27/10/26", "11.60", "6.25", "17.85", "Theo", "cash"],
}


def score(text, facts):
    t = " ".join(text.lower().split())
    hits = [f for f in facts if " ".join(f.lower().split()) in t]
    return len(hits), [f for f in facts if f not in hits]


readers = sys.argv[1:] or ["tesseract", "granite3.2-vision:2b", "qwen2.5vl:3b"]
results = []
for name, facts in FACTS.items():
    path = DOCS / name
    for r in readers:
        t0 = time.time()
        try:
            if r == "tesseract":
                out = engine.tesseract_read(path)
                if out is None:
                    print(f"{name:30} tesseract   not installed", flush=True)
                    continue
                text, extra = out["text"], f"conf {out['conf']}"
            else:
                text, extra = engine.vision_read(path, model=r), ""
        except Exception as e:
            text, extra = "", f"error: {e}"
        secs = time.time() - t0
        n, missed = score(text, facts)
        results.append({"file": name, "reader": r, "found": n, "of": len(facts), "secs": round(secs, 1),
                        "missed": missed, "extra": extra, "text": text})
        print(f"{name:30} {r:22} {n:2}/{len(facts):<2} {secs:6.1f}s  {extra}  missed: {', '.join(missed) or '-'}",
              flush=True)
        (Path(__file__).parent / "reader_results.json").write_text(json.dumps(results, indent=1))
