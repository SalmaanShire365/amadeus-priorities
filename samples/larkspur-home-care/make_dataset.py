"""Generate the Larkspur Home Care demo dataset (fictional) with planted issues.

Every person, client, payer contract and number here is invented. "Today" for the demo is
Monday 14 Dec 2026; the audited week is Sun 6 Dec - Sat 12 Dec 2026.
"""
import csv, json, os, shutil
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

OUT = os.path.dirname(os.path.abspath(__file__))
TODAY = date(2026, 12, 14)

CAREGIVERS = {
    "C01": "Maria Lopez", "C02": "James Okafor", "C03": "Priya Shah",
    "C04": "Tom Becker", "C05": "Aisha Noor", "C06": "Ben Carter",
}
CLIENTS = {
    "K01": "Edith Marsh", "K02": "Harold Voss", "K03": "Ruth Lindqvist",
    "K04": "Walter Brandt", "K05": "Gloria Pham", "K06": "Frank Delgado",
}
CLIENT_PAYER = {
    "K01": ("MA-PCA", "T1019"), "K02": ("EW", "S5130"), "K03": ("MA-PCA", "T1019"),
    "K04": ("PRIVATE", "T1019"), "K05": ("EW", "S5130"), "K06": ("MA-PCA", "T1019"),
}
RATES = {("MA-PCA", "T1019"): 6.12, ("EW", "S5130"): 5.85, ("PRIVATE", "T1019"): 8.00}
PAYER_NAMES = {"MA-PCA": "Medical Assistance - PCA", "EW": "Elderly Waiver", "PRIVATE": "Private Pay"}

D = lambda d: date(2026, 12, d)
SUN, MON, TUE, WED, THU, FRI, SAT = (D(6), D(7), D(8), D(9), D(10), D(11), D(12))

# ---- visits that really happened (EVV) -------------------------------------
visits = []  # (caregiver, client, date, start, end)
for d in (MON, TUE, WED, THU, FRI):
    visits.append(("C01", "K01", d, "08:00", "10:00"))
    visits.append(("C01", "K06", d, "11:00", "17:00"))          # C01 -> 10h+30h ... + Sat = 42h (I7 overtime)
visits.append(("C01", "K01", SAT, "08:00", "10:00"))             # I4: K01 goes to 48 units vs 40 authorized
for d in (MON, WED, FRI):
    visits.append(("C02", "K02", d, "09:00", "12:00"))
visits.append(("C04", "K02", THU, "13:00", "16:00"))             # I6 overlap part 1
visits.append(("C04", "K03", TUE, "15:00", "17:00"))
visits.append(("C04", "K03", THU, "15:00", "17:00"))             # I6 overlap part 2 (15:00-16:00)
visits.append(("C03", "K04", THU, "10:00", "13:00"))             # (Tue visit never happened: I2)
for d in (MON, WED, FRI):
    visits.append(("C05", "K05", d, "13:00", "15:00"))           # Fri not billed: I3
for d in (TUE, THU):
    visits.append(("C06", "K05", d, "09:00", "11:00"))           # I8: C06 CPR expired 30 Nov

def minutes(s, e):
    a = datetime.strptime(s, "%H:%M"); b = datetime.strptime(e, "%H:%M")
    return int((b - a).total_seconds() // 60)

visits.sort(key=lambda v: (v[2], v[3], v[0]))
evv_rows = []
for i, (cg, cl, d, s, e) in enumerate(visits, 1):
    payer, code = CLIENT_PAYER[cl]
    evv_rows.append({
        "visit_id": f"V{1000 + i}", "caregiver_id": cg, "caregiver_name": CAREGIVERS[cg],
        "client_id": cl, "client_name": CLIENTS[cl], "service_code": code,
        "date": d.isoformat(), "clock_in": s, "clock_out": e, "minutes": minutes(s, e),
        "evv_method": "mobile-gps",
    })

# ---- claims billed ----------------------------------------------------------
claims = []
n = 0
for v in evv_rows:
    if v["client_id"] == "K05" and v["date"] == FRI.isoformat():
        continue                                                 # I3 unbilled visit
    payer, code = CLIENT_PAYER[v["client_id"]]
    units = v["minutes"] // 15
    rate = RATES[(payer, code)]
    if v["client_id"] == "K02" and v["date"] == WED.isoformat():
        units = 16                                               # I1 overbilled (EVV = 12 units)
    if v["client_id"] == "K06" and v["date"] == WED.isoformat():
        rate = 6.50                                              # I5 rate mismatch (contract 6.12)
    n += 1
    claims.append({"claim_id": f"CLM-2612-{n:03d}", "visit_id": v["visit_id"], "client_id": v["client_id"],
                   "client_name": v["client_name"], "payer": payer, "service_code": code,
                   "date": v["date"], "caregiver_id": v["caregiver_id"], "units": units,
                   "rate": f"{rate:.2f}", "amount": f"{units * rate:.2f}"})
# I2 phantom claim: K04 Tue 8 Dec, no EVV visit (the family email says nobody came)
n += 1
claims.append({"claim_id": f"CLM-2612-{n:03d}", "visit_id": "", "client_id": "K04", "client_name": CLIENTS["K04"],
               "payer": "PRIVATE", "service_code": "T1019", "date": TUE.isoformat(), "caregiver_id": "C03",
               "units": 12, "rate": "8.00", "amount": "96.00"})
claims.sort(key=lambda c: (c["date"], c["client_id"]))

AUTHS = [
    ("K01", "MA-PCA", "T1019", 40, "2026-07-01", "2027-06-30"),
    ("K02", "EW", "S5130", 60, "2026-04-01", "2027-03-31"),
    ("K03", "MA-PCA", "T1019", 30, "2026-06-20", "2026-12-19"),   # I10 ends this Saturday
    ("K05", "EW", "S5130", 40, "2026-09-01", "2027-08-31"),
    ("K06", "MA-PCA", "T1019", 120, "2026-05-15", "2027-05-14"),
]
CREDS = [
    ("C01", "2027-08-14", "2027-03-02", "2025-01-10"),
    ("C02", "2027-05-20", "2026-12-24", "2024-11-02"),            # I9 TB test expires in 10 days
    ("C03", "2027-02-11", "2027-06-30", "2025-06-19"),
    ("C04", "2027-10-01", "2027-04-15", "2025-03-03"),
    ("C05", "2027-01-29", "2027-09-09", "2026-02-14"),
    ("C06", "2026-11-30", "2027-05-05", "2025-09-22"),            # I8 CPR expired before his shifts
]
POS = [
    ("PO-1188", "2026-11-24", "Midwest Medical Supply", "Adult briefs, size L (case)", 6, 42.00),
    ("PO-1192", "2026-11-30", "Midwest Medical Supply", "Nitrile gloves, M (box of 100)", 10, 11.50),
    ("PO-1195", "2026-12-01", "Midwest Medical Supply", "Hand sanitizer 16 oz", 12, 4.25),
]
INVOICES = [
    ("INV-44790", "PO-1188", "2026-11-28", "Adult briefs, size L (case)", 6, 42.00),
    ("INV-44802", "PO-1192", "2026-12-03", "Nitrile gloves, M (box of 100)", 14, 11.50),  # I12 qty 14 vs 10
    ("INV-44817", "PO-1195", "2026-12-04", "Hand sanitizer 16 oz", 12, 4.25),
    ("INV-44817", "PO-1195", "2026-12-10", "Hand sanitizer 16 oz", 12, 4.25),            # I11 duplicate
]

# ---- write files -------------------------------------------------------------
shutil.rmtree(os.path.join(OUT, "watched"), ignore_errors=True)
inbox = os.path.join(OUT, "watched")
for sub in ("timesheets", "billing", "reference", "hr", "purchasing", "email", "letters"):
    os.makedirs(os.path.join(inbox, sub), exist_ok=True)

def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

write_csv(f"{inbox}/timesheets/evv_export_2026-12-06_to_2026-12-12.csv", evv_rows)
write_csv(f"{inbox}/billing/claims_batch_2026-12-13.csv", claims)
write_csv(f"{inbox}/reference/payer_rates.csv",
          [{"payer": p, "payer_name": PAYER_NAMES[p], "service_code": c, "rate_per_unit": f"{r:.2f}", "unit": "15 min"}
           for (p, c), r in RATES.items()])
write_csv(f"{inbox}/reference/service_authorizations.csv",
          [{"client_id": k, "client_name": CLIENTS[k], "payer": p, "service_code": c, "units_per_week": u,
            "start_date": s, "end_date": e} for k, p, c, u, s, e in AUTHS])
write_csv(f"{inbox}/purchasing/purchase_orders.csv",
          [{"po_number": a, "order_date": b, "vendor": c, "item": d, "qty": e, "unit_price": f"{f:.2f}"} for a, b, c, d, e, f in POS])
write_csv(f"{inbox}/purchasing/vendor_invoices.csv",
          [{"invoice_number": a, "po_number": b, "received_date": c, "item": d, "qty": e, "unit_price": f"{f:.2f}",
            "total": f"{e * f:.2f}", "vendor": "Midwest Medical Supply"} for a, b, c, d, e, f in INVOICES])

from openpyxl import Workbook
wb = Workbook(); ws = wb.active; ws.title = "Credentials"
ws.append(["Caregiver ID", "Name", "CPR expires", "TB test expires", "Background study cleared"])
for cid, cpr, tb, bg in CREDS:
    ws.append([cid, CAREGIVERS[cid], date.fromisoformat(cpr), date.fromisoformat(tb), date.fromisoformat(bg)])
for col in "CDE":
    for cell in ws[col][1:]:
        cell.number_format = "yyyy-mm-dd"
wb.save(f"{inbox}/hr/caregiver_credentials.xlsx")

EMAILS = [
    ("licensing-noreply@health.state.example", "Home care license renewal reminder", datetime(2026, 12, 9, 8, 15),
     "Dear Licensee,\n\nOur records show the comprehensive home care license for Larkspur Home Care expires on "
     "January 31, 2027. Renewal applications and fees must be received by January 15, 2027 to avoid a lapse.\n\n"
     "Please include an updated list of managerial officials with your application.\n\nLicensing Division"),
    ("dana.whitcomb@county.example", "Care plan update needed - Ruth Lindqvist", datetime(2026, 12, 11, 14, 2),
     "Hi,\n\nRuth Lindqvist's PCA authorization ends on December 19. To process the renewal I need her updated "
     "care plan and the latest assessment by next Friday, December 18. Without it there may be a gap in authorized hours.\n\n"
     "Thanks,\nDana Whitcomb\nCase Manager"),
    ("claims@payer.example", "Remittance notice: claim CLM-2611-087 denied", datetime(2026, 12, 10, 6, 40),
     "Claim CLM-2611-087 (date of service 11/18/2026, client K02) was denied: missing EVV verification.\n"
     "Corrected claims must be resubmitted within 30 days of this notice.\n\nAmount: $70.20"),
    ("k.brandt.family@mail.example", "Nobody came for Dad on Tuesday", datetime(2026, 12, 9, 19, 31),
     "Hello,\n\nMy father Walter Brandt was expecting his aide on Tuesday morning (Dec 8) and nobody showed up. "
     "He waited until noon. We pay for these visits privately so I want to make sure we are not charged for it.\n\n"
     "Please call me back.\nKaren Brandt"),
    ("aisha.noor@larkspur.example", "Can't make my shifts Wednesday", datetime(2026, 12, 13, 21, 5),
     "Hi Rosa, I have a family emergency and can't work Wednesday the 16th. That's my 1pm with Gloria Pham. "
     "Sorry for the short notice. - Aisha"),
    ("billing@midwestmedsupply.example", "2027 price update", datetime(2026, 12, 8, 10, 0),
     "Dear customer,\n\nEffective January 1, 2027, nitrile glove pricing increases from $11.50 to $12.90 per box. "
     "Orders placed before December 28 ship at current pricing.\n\nMidwest Medical Supply"),
    ("news@homecarenews.example", "This week in home care: 5 tips for winter safety", datetime(2026, 12, 12, 7, 0),
     "Our weekly newsletter. Tip 1: keep walkways clear of ice. Tip 2: check smoke detectors..."),
    ("rosa.martinez@larkspur.example", "Payroll this week", datetime(2026, 12, 14, 7, 45),
     "Reminder: timesheets have to be approved by Wednesday so payroll can run on Thursday. "
     "Maria is over 40 hours this week so please double-check her overtime. - Rosa"),
]
for i, (frm, subj, when, body) in enumerate(EMAILS, 1):
    m = EmailMessage()
    m["From"] = frm; m["To"] = "owner@larkspur.example"; m["Subject"] = subj
    m["Date"] = format_datetime(when.astimezone()); m.set_content(body)
    with open(f"{inbox}/email/{when:%Y-%m-%d}_{i:02d}.eml", "wb") as f:
        f.write(bytes(m))

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
c = canvas.Canvas(f"{inbox}/letters/2026-12-08_state_survey_correction_order.pdf", pagesize=letter)
lines = [
    "STATE DEPARTMENT OF HEALTH - HOME CARE SURVEY UNIT", "", "December 8, 2026", "",
    "Larkspur Home Care", "Attn: Owner", "",
    "Re: Correction order following survey of November 19, 2026", "",
    "During the survey, surveyors found that 2 of 6 sampled employee files lacked documentation",
    "of current CPR training. This is a violation of the competency and training requirements.", "",
    "You must submit a written plan of correction by December 22, 2026. The plan must state how",
    "the agency will verify training status before each employee is scheduled.", "",
    "Failure to correct may result in a fine of up to $500 per violation.", "", "Survey Unit Supervisor",
]
y = 740
for line in lines:
    c.drawString(72, y, line); y -= 16
c.save()

# ---- labels: what a correct engine should find --------------------------------
def claim_for(client, d):
    return next(c for c in claims if c["client_id"] == client and c["date"] == d.isoformat())
def visit_for(cg, client, d):
    return next(v for v in evv_rows if v["caregiver_id"] == cg and v["client_id"] == client and v["date"] == d.isoformat())

k02 = claim_for("K02", WED); k06 = claim_for("K06", WED); k04 = claim_for("K04", TUE)
labels = {
    "today": TODAY.isoformat(),
    "audit_week": [SUN.isoformat(), SAT.isoformat()],
    "findings": [
        {"id": "I1", "type": "billed_more_than_worked", "severity": "high",
         "evidence": {"claim_id": k02["claim_id"], "visit_id": k02["visit_id"]},
         "detail": "Billed 16 units, EVV shows 12 (180 min)", "money_at_risk": round(4 * 5.85, 2)},
        {"id": "I2", "type": "billed_without_visit", "severity": "high",
         "evidence": {"claim_id": k04["claim_id"], "email": "email/2026-12-09_04.eml"},
         "detail": "Walter Brandt billed for Tue 8 Dec; no EVV visit; family email says nobody came",
         "money_at_risk": 96.00},
        {"id": "I3", "type": "visit_not_billed", "severity": "medium",
         "evidence": {"visit_id": visit_for("C05", "K05", FRI)["visit_id"]},
         "detail": "Gloria Pham Fri 11 Dec visit (8 units) has no claim", "money_at_risk": round(8 * 5.85, 2)},
        {"id": "I4", "type": "authorization_exceeded", "severity": "high",
         "evidence": {"client_id": "K01", "authorized_units": 40, "billed_units": 48},
         "detail": "Edith Marsh billed 48 units vs 40 authorized for the week", "money_at_risk": round(8 * 6.12, 2)},
        {"id": "I5", "type": "rate_mismatch", "severity": "medium",
         "evidence": {"claim_id": k06["claim_id"], "billed_rate": 6.50, "contract_rate": 6.12},
         "detail": "Frank Delgado Wed claim billed at $6.50/unit vs $6.12 contract",
         "money_at_risk": round(k06["units"] * (6.50 - 6.12), 2)},
        {"id": "I6", "type": "overlapping_shifts", "severity": "high",
         "evidence": {"caregiver_id": "C04", "visit_ids": [visit_for("C04", "K02", THU)["visit_id"], visit_for("C04", "K03", THU)["visit_id"]]},
         "detail": "Tom Becker clocked in at two clients 15:00-16:00 on Thu 10 Dec"},
        {"id": "I7", "type": "overtime", "severity": "low",
         "evidence": {"caregiver_id": "C01", "hours": 42.0}, "detail": "Maria Lopez worked 42 h (2 h overtime)"},
        {"id": "I8", "type": "worked_with_expired_credential", "severity": "high",
         "evidence": {"caregiver_id": "C06", "credential": "CPR", "expired": "2026-11-30",
                      "visit_ids": [visit_for("C06", "K05", TUE)["visit_id"], visit_for("C06", "K05", THU)["visit_id"]]},
         "detail": "Ben Carter worked 2 visits after CPR expired; same issue the state correction order cites"},
        {"id": "I9", "type": "credential_expiring", "severity": "medium",
         "evidence": {"caregiver_id": "C02", "credential": "TB test", "expires": "2026-12-24"},
         "detail": "James Okafor TB test expires in 10 days"},
        {"id": "I10", "type": "authorization_ending", "severity": "high",
         "evidence": {"client_id": "K03", "end_date": "2026-12-19", "email": "email/2026-12-11_02.eml"},
         "detail": "Ruth Lindqvist authorization ends Sat 19 Dec; county needs care plan by Fri 18 Dec"},
        {"id": "I11", "type": "duplicate_vendor_invoice", "severity": "medium",
         "evidence": {"invoice_number": "INV-44817"}, "detail": "INV-44817 received twice ($51.00 each)",
         "money_at_risk": 51.00},
        {"id": "I12", "type": "invoice_quantity_mismatch", "severity": "medium",
         "evidence": {"po_number": "PO-1192", "invoice_number": "INV-44802", "ordered": 10, "invoiced": 14},
         "detail": "Gloves invoiced 14 boxes vs 10 ordered", "money_at_risk": 46.00},
    ],
    "deadlines": [
        {"id": "D1", "title": "Submit home care license renewal", "due": "2027-01-15", "source": "email/2026-12-09_01.eml"},
        {"id": "D2", "title": "Send Ruth Lindqvist care plan to county case manager", "due": "2026-12-18", "source": "email/2026-12-11_02.eml"},
        {"id": "D3", "title": "Resubmit denied claim CLM-2611-087", "due": "2027-01-09", "source": "email/2026-12-10_03.eml"},
        {"id": "D4", "title": "Submit plan of correction to state survey unit", "due": "2026-12-22", "source": "letters/2026-12-08_state_survey_correction_order.pdf"},
        {"id": "D5", "title": "Approve timesheets for payroll", "due": "2026-12-16", "source": "email/2026-12-14_08.eml"},
        {"id": "D6", "title": "Order gloves before price increase", "due": "2026-12-28", "source": "email/2026-12-08_06.eml"},
    ],
    "email_digest": {
        "needs_action": ["email/2026-12-09_04.eml", "email/2026-12-11_02.eml", "email/2026-12-13_05.eml",
                         "email/2026-12-10_03.eml", "email/2026-12-09_01.eml", "email/2026-12-14_08.eml"],
        "fyi": ["email/2026-12-08_06.eml"],
        "ignore": ["email/2026-12-12_07.eml"],
        "notes": "05 needs coverage for Wed 16 Dec 1pm (Gloria Pham)",
    },
    "cross_links": [
        {"finding": "I2", "with": "email/2026-12-09_04.eml", "why": "family complaint corroborates phantom claim"},
        {"finding": "I8", "with": "letters/2026-12-08_state_survey_correction_order.pdf", "why": "state already cited missing CPR records"},
        {"finding": "I10", "with": "email/2026-12-11_02.eml", "why": "county request is the fix for the ending authorization"},
        {"finding": "I7", "with": "email/2026-12-14_08.eml", "why": "office manager also noticed the overtime"},
    ],
}
with open(os.path.join(OUT, "labels.json"), "w") as f:
    json.dump(labels, f, indent=2)
print("wrote", OUT)
print(len(evv_rows), "visits,", len(claims), "claims,", len(EMAILS), "emails")
