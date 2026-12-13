# Larkspur Home Care (fictional demo data)

A made-up home-care agency for demos and tests. Every name, client, payer and number is invented.

- "Today" is Monday 14 Dec 2026; the audited week is Sun 6 - Sat 12 Dec 2026.
- `watched/`: what the office would drop in the folder: EVV timesheet export, claims batch, service
  authorizations, payer rates, caregiver credentials (.xlsx), purchase orders, vendor invoices, 8 emails
  (.eml) and a state survey letter (.pdf).
- `labels.json`: the expected answers: 12 audit findings, 6 deadlines, the email digest and 4 cross-links.
- `make_dataset.py`: regenerates `watched/` and `labels.json` (needs openpyxl and reportlab).

Planted stories worth showing in a demo:
1. Walter Brandt was billed for Tue 8 Dec, there's no visit record, and his daughter emailed that nobody came.
2. Ben Carter worked two visits after his CPR expired, and the state's correction order is about missing CPR records.
3. Ruth Lindqvist's authorization ends Sat 19 Dec; the county needs her care plan by Fri 18 Dec.
