"""Deterministic audit rules for home-care back-office data.

Every finding carries evidence pointers (file, row key) so the dashboard can show proof.
No model is used here: these checks must be exact and repeatable.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

UNIT_MINUTES = 15


@dataclass
class Finding:
    type: str
    severity: str            # high | medium | low
    title: str
    detail: str
    evidence: list[dict] = field(default_factory=list)   # [{"file":..., "key":..., "row":{...}}]
    money_at_risk: float | None = None
    keys: dict = field(default_factory=dict)              # stable identifiers for dedup / labels


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def read_xlsx(path: Path) -> list[dict]:
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h).strip().lower().replace(" ", "_") for h in rows[0]]
    out = []
    for r in rows[1:]:
        rec = {}
        for k, v in zip(head, r):
            rec[k] = v.date().isoformat() if isinstance(v, datetime) else (v.isoformat() if isinstance(v, date) else v)
        out.append(rec)
    return out


def _t(d: str, hm: str) -> datetime:
    return datetime.fromisoformat(f"{d}T{hm}")


def ev(file: str, key: str, row: dict) -> dict:
    return {"file": file, "key": key, "row": row}


# ---- hours vs billing ------------------------------------------------------------

def audit_billing(visits, claims, rates, auths, files) -> list[Finding]:
    out: list[Finding] = []
    vfile, cfile, rfile, afile = files["visits"], files["claims"], files["rates"], files["auths"]
    by_visit = {v["visit_id"]: v for v in visits}
    claimed_visits = {c["visit_id"] for c in claims if c.get("visit_id")}
    rate_of = {(r["payer"], r["service_code"]): float(r["rate_per_unit"]) for r in rates}

    for c in claims:
        units, rate = int(c["units"]), float(c["rate"])
        v = by_visit.get(c.get("visit_id") or "")
        if v is None:
            # try to match by client + date in case the visit id is missing
            v = next((x for x in visits if x["client_id"] == c["client_id"] and x["date"] == c["date"]), None)
        if v is None:
            out.append(Finding("billed_without_visit", "high",
                f"Billed with no visit record: {c['client_name']} on {c['date']}",
                f"Claim {c['claim_id']} bills {units} units (${float(c['amount']):.2f}) but the EVV export has no visit "
                f"for this client on that date.",
                [ev(cfile, c["claim_id"], c)], float(c["amount"]), {"claim_id": c["claim_id"]}))
            continue
        worked_units = int(v["minutes"]) // UNIT_MINUTES
        if units > worked_units:
            out.append(Finding("billed_more_than_worked", "high",
                f"Billed more than worked: {c['client_name']} on {c['date']}",
                f"Claim {c['claim_id']} bills {units} units; visit {v['visit_id']} ({v['clock_in']}-{v['clock_out']}) "
                f"supports {worked_units}.",
                [ev(cfile, c["claim_id"], c), ev(vfile, v["visit_id"], v)],
                round((units - worked_units) * rate, 2), {"claim_id": c["claim_id"], "visit_id": v["visit_id"]}))
        contract = rate_of.get((c["payer"], c["service_code"]))
        if contract is not None and abs(rate - contract) > 0.005:
            out.append(Finding("rate_mismatch", "medium",
                f"Rate differs from contract: {c['client_name']} on {c['date']}",
                f"Claim {c['claim_id']} uses ${rate:.2f}/unit; the {c['payer']} {c['service_code']} contract rate is ${contract:.2f}.",
                [ev(cfile, c["claim_id"], c), ev(rfile, f"{c['payer']}/{c['service_code']}", {"rate_per_unit": contract})],
                round(units * abs(rate - contract), 2), {"claim_id": c["claim_id"]}))

    for v in visits:
        if v["visit_id"] not in claimed_visits and not any(
                c["client_id"] == v["client_id"] and c["date"] == v["date"] for c in claims):
            payer = next((c["payer"] for c in claims if c["client_id"] == v["client_id"]), None)
            r = rate_of.get((payer, v["service_code"]), 0.0)
            units = int(v["minutes"]) // UNIT_MINUTES
            out.append(Finding("visit_not_billed", "medium",
                f"Visit not billed: {v['client_name']} on {v['date']}",
                f"Visit {v['visit_id']} by {v['caregiver_name']} ({v['clock_in']}-{v['clock_out']}, {units} units) has no claim.",
                [ev(vfile, v["visit_id"], v)], round(units * r, 2), {"visit_id": v["visit_id"]}))

    billed = defaultdict(int)
    for c in claims:
        billed[(c["client_id"], c["service_code"])] += int(c["units"])
    for a in auths:
        k = (a["client_id"], a["service_code"])
        cap = int(a["units_per_week"])
        if billed.get(k, 0) > cap:
            over = billed[k] - cap
            r = rate_of.get((a["payer"], a["service_code"]), 0.0)
            out.append(Finding("authorization_exceeded", "high",
                f"Over authorized hours: {a['client_name']}",
                f"{billed[k]} units billed this week against {cap} authorized ({a['payer']} {a['service_code']}). "
                f"The extra {over} units may not be paid.",
                [ev(afile, a["client_id"], a)] + [ev(cfile, c["claim_id"], c) for c in claims
                                                   if (c["client_id"], c["service_code"]) == k],
                round(over * r, 2), {"client_id": a["client_id"]}))
    return out


def audit_schedule(visits, vfile, overtime_hours=40) -> list[Finding]:
    out: list[Finding] = []
    by_cg = defaultdict(list)
    for v in visits:
        by_cg[v["caregiver_id"]].append(v)
    for cg, vs in by_cg.items():
        vs.sort(key=lambda v: (v["date"], v["clock_in"]))
        for a, b in zip(vs, vs[1:]):
            if a["date"] == b["date"] and _t(b["date"], b["clock_in"]) < _t(a["date"], a["clock_out"]):
                out.append(Finding("overlapping_shifts", "high",
                    f"Same caregiver at two clients at once: {a['caregiver_name']} on {a['date']}",
                    f"{a['caregiver_name']} is clocked in with {a['client_name']} until {a['clock_out']} and with "
                    f"{b['client_name']} from {b['clock_in']}.",
                    [ev(vfile, a["visit_id"], a), ev(vfile, b["visit_id"], b)], None,
                    {"caregiver_id": cg, "visit_ids": [a["visit_id"], b["visit_id"]]}))
        hours = sum(int(v["minutes"]) for v in vs) / 60
        if hours > overtime_hours:
            out.append(Finding("overtime", "low", f"Overtime: {vs[0]['caregiver_name']}",
                f"{hours:.1f} hours this week ({hours - overtime_hours:.1f} over {overtime_hours}).",
                [ev(vfile, v["visit_id"], v) for v in vs], None, {"caregiver_id": cg, "hours": hours}))
    return out


# ---- credentials and authorizations over time ---------------------------------------

def audit_credentials(creds, visits, today: date, cfile, vfile, warn_days=30) -> list[Finding]:
    out: list[Finding] = []
    cred_cols = {k: k.replace("_expires", "").replace("_", " ").upper().replace("TB TEST", "TB test")
                 for k in (creds[0].keys() if creds else []) if k.endswith("_expires")}
    for c in creds:
        cid = c["caregiver_id"]
        for col, label in cred_cols.items():
            exp = date.fromisoformat(str(c[col]))
            worked_after = [v for v in visits if v["caregiver_id"] == cid and date.fromisoformat(v["date"]) > exp]
            if worked_after:
                out.append(Finding("worked_with_expired_credential", "high",
                    f"Worked with expired {label}: {c['name']}",
                    f"{label} expired {exp.isoformat()}; {len(worked_after)} visit(s) after that date.",
                    [ev(cfile, cid, c)] + [ev(vfile, v["visit_id"], v) for v in worked_after], None,
                    {"caregiver_id": cid, "credential": label}))
            elif today <= exp <= today + timedelta(days=warn_days):
                out.append(Finding("credential_expiring", "medium",
                    f"{label} expiring: {c['name']}", f"{label} expires {exp.isoformat()} ({(exp - today).days} days).",
                    [ev(cfile, cid, c)], None, {"caregiver_id": cid, "credential": label}))
    return out


def audit_auth_ending(auths, today: date, afile, warn_days=14) -> list[Finding]:
    out = []
    for a in auths:
        end = date.fromisoformat(a["end_date"])
        if today <= end <= today + timedelta(days=warn_days):
            out.append(Finding("authorization_ending", "high", f"Authorization ending: {a['client_name']}",
                f"{a['payer']} {a['service_code']} authorization ends {end.isoformat()} ({(end - today).days} days). "
                f"Renewal paperwork must reach the case manager before then.",
                [ev(afile, a["client_id"], a)], None, {"client_id": a["client_id"]}))
    return out


# ---- purchasing -------------------------------------------------------------------------

def audit_purchasing(pos, invoices, pfile, ifile) -> list[Finding]:
    out = []
    seen = defaultdict(list)
    for inv in invoices:
        seen[inv["invoice_number"]].append(inv)
    for num, rows in seen.items():
        if len(rows) > 1:
            out.append(Finding("duplicate_vendor_invoice", "medium", f"Invoice received twice: {num}",
                f"{num} appears {len(rows)} times (received {', '.join(r['received_date'] for r in rows)}). "
                f"Pay it once.", [ev(ifile, num, r) for r in rows], float(rows[0]["total"]) * (len(rows) - 1),
                {"invoice_number": num}))
    po_of = {p["po_number"]: p for p in pos}
    for num, rows in seen.items():
        inv = rows[0]
        po = po_of.get(inv["po_number"])
        if po and int(inv["qty"]) != int(po["qty"]):
            diff = int(inv["qty"]) - int(po["qty"])
            out.append(Finding("invoice_quantity_mismatch", "medium", f"Invoice quantity differs from order: {num}",
                f"{num} bills {inv['qty']} x {inv['item']}; {po['po_number']} ordered {po['qty']}.",
                [ev(ifile, num, inv), ev(pfile, po["po_number"], po)], round(abs(diff) * float(inv["unit_price"]), 2),
                {"po_number": po["po_number"], "invoice_number": num}))
    return out


# ---- entry point --------------------------------------------------------------------------

SOURCES = {  # export -> where it lives in the watched folder; the newest file name wins
    "visits": "timesheets/*.csv", "claims": "billing/*.csv",
    "rates": "reference/payer_rates.csv", "auths": "reference/service_authorizations.csv",
    "creds": "hr/*.xlsx", "pos": "purchasing/purchase_orders.csv",
    "invoices": "purchasing/vendor_invoices.csv",
}

# Column patterns that identify each export when folder patterns don't match
HEADERS = {
    "visits": ["visit_id", "clock_in", "clock_out", "minutes"],
    "claims": ["claim_id", "units", "rate", "amount"],
    "rates": ["payer", "service_code", "rate_per_unit"],
    "auths": ["client_id", "units_per_week", "end_date"],
    "creds": ["caregiver_id", "name"],  # plus a column ending in _expires, see identify()
    "pos": ["po_number", "order_date", "qty"],
    "invoices": ["invoice_number", "po_number", "received_date", "total"],
}


def _read_headers(path: Path) -> list[str] | None:
    """Return normalised header row for a CSV or XLSX, or None if unreadable."""
    try:
        if path.suffix == ".xlsx":
            from openpyxl import load_workbook
            ws = load_workbook(path, read_only=True, data_only=True).active
            row = next(ws.iter_rows(values_only=True), None)
            if row is None:
                return None
            return [str(h).strip().lower().replace(" ", "_") for h in row]
        if path.suffix == ".csv":
            with open(path, newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames:
                    return [h.strip().lower().replace(" ", "_") for h in reader.fieldnames]
    except Exception:
        pass
    return None


def identify(path: Path) -> str | None:
    """Return the export key that matches this file's headers, or None."""
    headers = _read_headers(path)
    if headers is None:
        return None
    best: str | None = None
    best_count = 0
    for key, pattern in HEADERS.items():
        if key == "creds" and not any(h.endswith("_expires") for h in headers):
            continue  # a staff phone list has ids and names too
        matched = sum(1 for h in pattern if h in headers)
        if matched > best_count:
            best_count = matched
            best = key
    if best is not None and (best_count >= 3 or best_count == len(HEADERS[best])):
        return best
    return None


def find_sources(watched: Path) -> dict:
    """{export: path or None} for every export the checks use."""
    hits = {k: sorted(watched.glob(pattern)) for k, pattern in SOURCES.items()}
    result = {k: v[-1] if v else None for k, v in hits.items()}
    # Fallback: for exports still missing, search all files by header
    missing = [k for k, p in result.items() if p is None]
    if missing:
        for f in sorted(watched.rglob("*")):
            if not f.is_file() or f.suffix not in (".csv", ".xlsx"):
                continue
            key = identify(f)
            if key in missing and result[key] is None:
                result[key] = f
                missing.remove(key)
    return result


def run_all(watched: Path, today: date) -> list[Finding]:
    p = find_sources(watched)
    rel = {k: str(v.relative_to(watched)) for k, v in p.items() if v}
    visits = read_csv(p["visits"]) if p["visits"] else []
    claims = read_csv(p["claims"]) if p["claims"] else []
    rates = read_csv(p["rates"]) if p["rates"] else []
    auths = read_csv(p["auths"]) if p["auths"] else []
    creds = read_xlsx(p["creds"]) if p["creds"] else []
    pos = read_csv(p["pos"]) if p["pos"] else []
    invoices = read_csv(p["invoices"]) if p["invoices"] else []

    findings: list[Finding] = []
    if visits and claims:
        findings += audit_billing(visits, claims, rates, auths, rel)
    if visits:
        findings += audit_schedule(visits, rel["visits"])
    if creds:
        findings += audit_credentials(creds, visits, today, rel["creds"], rel.get("visits", ""))
    if auths:
        findings += audit_auth_ending(auths, today, rel["auths"])
    if pos and invoices:
        findings += audit_purchasing(pos, invoices, rel["pos"], rel["invoices"])
    order = {"high": 0, "medium": 1, "low": 2}
    findings.sort(key=lambda f: (order[f.severity], -(f.money_at_risk or 0)))
    return findings


if __name__ == "__main__":
    import json, sys
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "larkspur-home-care/watched")
    today = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date.today()
    for f in run_all(root, today):
        risk = f" (${f.money_at_risk:.2f})" if f.money_at_risk else ""
        print(f"[{f.severity:6}] {f.type:32} {f.title}{risk}")
