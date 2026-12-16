"""Build a member's disclosed trade history from House Clerk financial disclosures.

Sources (all from https://disclosures-clerk.house.gov):
  - Yearly filing indexes: public_disc/financial-pdfs/{year}FD.zip
  - Periodic Transaction Reports (PTRs): public_disc/ptr-pdfs/{year}/{doc_id}.pdf
  - Annual reports and amendments: public_disc/financial-pdfs/{year}/{doc_id}.pdf

Electronic annual reports are parsed from their Schedule B (Transactions).
Scanned paper filings cannot be parsed as text; their trades are transcribed
by hand into data/manual_scanned_trades.csv.

Usage: python scripts/build_trades.py [--last Beatty --first Joyce] [--download]
"""
import argparse, csv, glob, io, os, re, subprocess, xml.etree.ElementTree as ET, zipfile
from datetime import datetime
import pdfplumber

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://disclosures-clerk.house.gov/public_disc"
TYPES = {"P": "Periodic Transaction Report", "O": "Annual Report", "A": "Amendment",
         "X": "Extension request", "C": "Candidate report", "T": "Termination report"}
TX = {"P": "Purchase", "S": "Sale", "E": "Exchange"}


def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        subprocess.run(["curl", "-sfL", "-o", path, url], check=True)
    return path


def filings(last, first, years):
    out, seen = [], set()
    for y in years:
        z = fetch(f"{BASE}/financial-pdfs/{y}FD.zip", f"{ROOT}/data/raw/{y}FD.zip")
        with zipfile.ZipFile(z) as zf:
            root = ET.parse(io.BytesIO(zf.read(f"{y}FD.xml"))).getroot()
        for m in root:
            d = {c.tag: (c.text or "").strip() for c in m}
            if d.get("Last", "").lower() == last.lower() and d.get("First", "").lower().startswith(first.lower()):
                if d["DocID"] not in seen:
                    seen.add(d["DocID"]); out.append(d)
    return out


def pdf_path(f):
    sub = "ptr-pdfs" if f["FilingType"] == "P" else "financial-pdfs"
    url = f"{BASE}/{sub}/{f['Year']}/{f['DocID']}.pdf"
    return url, fetch(url, f"{ROOT}/data/ptr_pdfs/{f['FilingType']}_{f['Year']}_{f['DocID']}.pdf")


ROW = re.compile(r"^(?P<asset>.+?)\s+(?P<date>\d{2}/\d{1,2}/\d{4})\s+(?P<tx>[PSEpse])(?:\s*\(partial\))?\s+"
                 r"(?P<amt>\$[\d,]+\s*-(?:\s*\$[\d,]+)?|Over \$[\d,]+)", re.I)


def schedule_b(text):
    """Return trade rows from the Schedule B section of an electronic report."""
    text = text.replace("\x00", "")  # newer PDFs drop small-caps letters as null bytes
    low = text.lower()
    # Newer PDFs drop most small-caps letters ("S  B: T"); match both forms.
    m = re.search(r"schedule b: transactions|\ns\s*b: t\s", low)
    if not m:
        return []
    end = re.search(r"schedule c:|\ns\s*c: e", low[m.end():])
    lines = text[m.end(): m.end() + (end.start() if end else 2000)].splitlines()
    rows = []
    for i, line in enumerate(lines):
        r = ROW.match(line.strip())
        if not r:
            continue
        amt = r["amt"].strip()
        if amt.endswith("-") and i + 1 < len(lines) and lines[i + 1].strip().startswith("$"):
            amt = f"{amt} {lines[i + 1].strip().split()[0]}"
        asset = re.sub(r"\s*\[(\w\w)\]$", "", r["asset"]).strip()
        atype = re.search(r"\[(\w\w)\]", r["asset"])
        rows.append({"asset": asset, "asset_code": atype.group(1) if atype else "",
                     "transaction_type": TX[r["tx"].upper()],
                     "transaction_date": datetime.strptime(r["date"], "%m/%d/%Y").date().isoformat(),
                     "amount_range": re.sub(r"\s*-\s*", " - ", amt)})
    return rows


def asset_type(asset, code):
    if code in ("RP",) or re.search(r"\d+ .*(st|street|road|avenue|ave|circle)\b", asset, re.I):
        return "Real estate"
    if code in ("ST",):
        return "Stock"
    if code in ("OT",) and re.search(r"portfolio|unit", asset, re.I):
        return "Unit investment trust"
    return code or "Other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--last", default="Beatty"); ap.add_argument("--first", default="Joyce")
    ap.add_argument("--start", type=int, default=2012); ap.add_argument("--end", type=int, default=2026)
    a = ap.parse_args()
    slug = a.last.lower()
    fl = filings(a.last, a.first, range(a.start, a.end + 1))
    fl.sort(key=lambda f: datetime.strptime(f["FilingDate"], "%m/%d/%Y"))

    with open(f"{ROOT}/data/{slug}_filings_index.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["DocID", "FilingType", "filing_type_name", "Year", "FilingDate", "url", "text_readable"])
        w.writeheader()
        trades = {}
        for f in fl:
            url, path = pdf_path(f)
            with pdfplumber.open(path) as p:
                text = "\n".join(pg.extract_text() or "" for pg in p.pages)
            readable = len(text.strip()) > 200
            w.writerow({"DocID": f["DocID"], "FilingType": f["FilingType"], "filing_type_name": TYPES.get(f["FilingType"], f["FilingType"]),
                        "Year": f["Year"], "FilingDate": f["FilingDate"], "url": url, "text_readable": readable})
            for r in schedule_b(text) if readable else []:
                key = (re.sub(r"\W", "", r["asset"].lower())[:12], r["transaction_date"], r["transaction_type"])
                fd = datetime.strptime(f["FilingDate"], "%m/%d/%Y").date().isoformat()
                if key in trades:  # same trade repeated in an amendment: keep first filing, list the rest
                    trades[key]["also_reported_in"] += f" {f['DocID']}"
                    continue
                trades[key] = {"member": f"{a.first} {a.last}", "filing_type": TYPES[f["FilingType"]],
                               "doc_id": f["DocID"], "filing_date": fd, "asset": r["asset"],
                               "asset_type": asset_type(r["asset"], r["asset_code"]), "owner": "",
                               "transaction_type": r["transaction_type"], "transaction_date": r["transaction_date"],
                               "notification_date": "", "amount_range": r["amount_range"], "source_url": url,
                               "note": f"Annual report Schedule B, calendar year {int(f['Year'])}" if f["FilingType"] == "O"
                               else f"Amendment to calendar year {f['Year']} report",
                               "also_reported_in": ""}

    manual = f"{ROOT}/data/manual_scanned_trades.csv"
    rows = list(trades.values())
    if os.path.exists(manual):
        for r in csv.DictReader(open(manual)):
            r["also_reported_in"] = ""; rows.append(r)

    def lo_hi(rng):
        n = [int(x.replace(",", "")) for x in re.findall(r"\$([\d,]+)", rng)]
        return (n[0], n[1] if len(n) > 1 else "")
    for r in rows:
        r["amount_low"], r["amount_high"] = lo_hi(r["amount_range"])
    rows.sort(key=lambda r: r["transaction_date"])
    cols = ["member", "transaction_date", "transaction_type", "asset", "asset_type", "owner", "amount_range",
            "amount_low", "amount_high", "notification_date", "filing_type", "doc_id", "filing_date",
            "also_reported_in", "source_url", "note"]
    os.makedirs(f"{ROOT}/output", exist_ok=True)
    with open(f"{ROOT}/output/{slug}_trades.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r["transaction_date"], r["transaction_type"], r["asset_type"], r["asset"], r["amount_range"], r["doc_id"])
    print(len(rows), "trades;", len(fl), "filings")


if __name__ == "__main__":
    main()
