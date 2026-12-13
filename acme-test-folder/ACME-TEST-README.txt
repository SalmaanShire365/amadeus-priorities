Acme Plumbing test data (fictional). "Today" for this data is Wed 2 Dec 2026.

Unzip into your spike folder:
  unzip -o acme-test-folder.zip -d ~/AMADEUS/spike

1) See it in the dashboard:
  cd ~/AMADEUS/spike
  SPIKE_TODAY=2026-12-02 SPIKE_BUSINESS="Acme Plumbing, a two-van plumbing company" python3 engine.py --fresh
  open http://127.0.0.1:8765

2) Score it (labels say what a careful person would find):
  SPIKE_BUSINESS="Acme Plumbing, a two-van plumbing company" python3 eval.py -v --save runs/qwen3b-acme.json 2>&1 | tee runs/qwen3b-acme.txt

watched/     12 business files the engine reads
evals/docs/  the same 12 files, for eval.py
evals/labels/ the expected items for each file
