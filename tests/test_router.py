"""Tests for header-based export identification (section A)."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from audits import identify, find_sources, HEADERS, SOURCES
import csv

# ---- identify ------------------------------------------------------------------

def test_identify_returns_key_when_three_headers_match():
    with TemporaryDirectory() as td:
        f = Path(td) / "data.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["visit_id", "client_name", "clock_in", "clock_out", "minutes"])
            w.writerow(["v1", "Alice", "08:00", "14:00", "360"])
        assert identify(f) == "visits"


def test_identify_returns_none_when_too_few_headers_match():
    with TemporaryDirectory() as td:
        f = Path(td) / "data.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["name", "date"])
            w.writerow(["Alice", "2026-12-01"])
        assert identify(f) is None


def test_identify_returns_none_for_non_csv_xlsx():
    with TemporaryDirectory() as td:
        f = Path(td) / "data.txt"
        f.write_text("hello")
        assert identify(f) is None


def test_identify_claims():
    with TemporaryDirectory() as td:
        f = Path(td) / "claims.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["claim_id", "units", "rate", "amount"])
            w.writerow(["c1", "4", "35.00", "140.00"])
        assert identify(f) == "claims"


def test_identify_rates():
    with TemporaryDirectory() as td:
        f = Path(td) / "rates.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["payer", "service_code", "rate_per_unit"])
            w.writerow(["Medicare", "99344", "35.00"])
        assert identify(f) == "rates"


def test_identify_auths():
    with TemporaryDirectory() as td:
        f = Path(td) / "auths.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["client_id", "units_per_week", "end_date"])
            w.writerow(["cl1", "8", "2027-01-01"])
        assert identify(f) == "auths"


def test_identify_creds():
    with TemporaryDirectory() as td:
        f = Path(td) / "creds.xlsx"
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Caregiver ID", "Name", "CPR expires"])
        ws.append(["cg1", "Bob", "2027-08-14"])
        wb.save(f)
        assert identify(f) == "creds"


def test_staff_phone_list_is_not_the_credentials_export():
    with TemporaryDirectory() as td:
        f = Path(td) / "staff_phone_list.csv"
        f.write_text("caregiver_id,name,phone\nC06,Ben Carter,555-0106\n")
        assert identify(f) is None
        assert find_sources(Path(td))["creds"] is None


def test_identify_pos():
    with TemporaryDirectory() as td:
        f = Path(td) / "pos.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["po_number", "order_date", "qty"])
            w.writerow(["po1", "2026-12-01", "10"])
        assert identify(f) == "pos"


def test_identify_invoices():
    with TemporaryDirectory() as td:
        f = Path(td) / "invoices.csv"
        with open(f, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["invoice_number", "po_number", "received_date", "total"])
            w.writerow(["inv1", "po1", "2026-12-05", "250.00"])
        assert identify(f) == "invoices"


# ---- find_sources fallback ------------------------------------------------------

def test_find_sources_fallback_to_headers():
    with TemporaryDirectory() as td:
        w = Path(td)
        # No folders match SOURCES patterns; file lives in root
        with open(w / "random_data.csv", "w", newline="") as fh:
            csv.writer(fh).writerow(["claim_id", "units", "rate", "amount"])
            csv.writer(fh).writerow(["c1", "4", "35.00", "140.00"])
        result = find_sources(w)
        assert result["claims"] == w / "random_data.csv"


def test_find_sources_prioritises_folder_over_header():
    with TemporaryDirectory() as td:
        w = Path(td)
        (w / "billing").mkdir()
        with open(w / "billing" / "old.csv", "w", newline="") as fh:
            csv.writer(fh).writerow(["claim_id", "units", "rate", "amount"])
            csv.writer(fh).writerow(["c1", "4", "35.00", "140.00"])
        with open(w / "weird.csv", "w", newline="") as fh:
            csv.writer(fh).writerow(["claim_id", "units", "rate", "amount"])
            csv.writer(fh).writerow(["c2", "2", "30.00", "60.00"])
        result = find_sources(w)
        assert result["claims"] == w / "billing" / "old.csv"


if __name__ == "__main__":
    test_identify_returns_key_when_three_headers_match()
    test_identify_returns_none_when_too_few_headers_match()
    test_identify_returns_none_for_non_csv_xlsx()
    test_identify_claims()
    test_identify_rates()
    test_identify_auths()
    test_identify_creds()
    test_staff_phone_list_is_not_the_credentials_export()
    test_identify_pos()
    test_identify_invoices()
    test_find_sources_fallback_to_headers()
    test_find_sources_prioritises_folder_over_header()
    print("all router tests passed")
