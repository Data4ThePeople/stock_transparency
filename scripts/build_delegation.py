"""Build disclosed trade histories for the Ohio U.S. House delegation from House Clerk filings.

Sources (all from https://disclosures-clerk.house.gov):
  - Yearly filing indexes: public_disc/financial-pdfs/{year}FD.zip
  - Periodic Transaction Reports (PTRs): public_disc/ptr-pdfs/{year}/{doc_id}.pdf
  - Annual reports and amendments: public_disc/financial-pdfs/{year}/{doc_id}.pdf

Electronic PTRs are parsed from their transaction table. Electronic annual reports and
amendments are parsed from Schedule B (Transactions). Scanned paper filings have no text
layer; their trades are typed in by hand in data/manual_scanned_trades.csv.

A trade reported in more than one filing (a PTR and the annual report, or an amendment) is
kept once, from the earliest filing; later filings are listed in also_reported_in.

Usage: python3 scripts/build_delegation.py
"""
import csv, glob, io, os, re, subprocess, xml.etree.ElementTree as ET, zipfile
from collections import Counter, defaultdict
from datetime import datetime
import pdfplumber

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://disclosures-clerk.house.gov/public_disc"
YEARS = range(2012, 2027)
TYPES = {"P": "Periodic Transaction Report", "O": "Annual Report", "A": "Amendment",
         "X": "Extension request", "T": "Termination report", "H": "New filer report",
         "G": "Gift/travel report"}
TX = {"P": "Purchase", "S": "Sale", "E": "Exchange"}

# Current Ohio House delegation (119th Congress), as listed in the Clerk's 2025-2026 indexes.
MEMBERS = [  # district, last, first-name token as it appears in the index, display name, party
    ("OH01", "Landsman", "Greg", "Greg Landsman", "D"),
    ("OH02", "Taylor", "David", "David Taylor", "R"),
    ("OH03", "Beatty", "Joyce", "Joyce Beatty", "D"),
    ("OH04", "Jordan", "James", "Jim Jordan", "R"),
    ("OH05", "Latta", "Robert", "Bob Latta", "R"),
    ("OH06", "Rulli", "Michael", "Michael Rulli", "R"),
    ("OH07", "Miller", "Max", "Max Miller", "R"),
    ("OH08", "Davidson", "Warren", "Warren Davidson", "R"),
    ("OH09", "Kaptur", "Marcy", "Marcy Kaptur", "D"),
    ("OH10", "Turner", "Michael", "Mike Turner", "R"),
    ("OH11", "Brown", "Shontel", "Shontel Brown", "D"),
    ("OH12", "Balderson", "Troy", "Troy Balderson", "R"),
    ("OH13", "Sykes", "Emilia", "Emilia Sykes", "D"),
    ("OH14", "Joyce", "David", "Dave Joyce", "R"),
    ("OH15", "Carey", "Mike", "Mike Carey", "R"),
]

# Date each member was first sworn in to the House (Clerk / Bioguide)
SWORN_IN = {"Greg Landsman": "2023-01-03", "David Taylor": "2025-01-03", "Joyce Beatty": "2013-01-03",
            "Jim Jordan": "2007-01-04", "Bob Latta": "2007-12-13", "Michael Rulli": "2024-06-25",
            "Max Miller": "2023-01-03", "Warren Davidson": "2016-06-09", "Marcy Kaptur": "1983-01-03",
            "Mike Turner": "2003-01-07", "Shontel Brown": "2021-11-04", "Troy Balderson": "2018-09-05",
            "Emilia Sykes": "2023-01-03", "Dave Joyce": "2013-01-03", "Mike Carey": "2021-11-04"}

# Scanned filings that were read and hold no trades in scope (see data/manual/README notes in DATASETS)
SCANNED_NO_TRADES = {"9105668": "Beatty letter amending 2013 report: trip not taken; no trades",
                     "9111525": "Beatty letter adding Schedule A and C items for 2011-2016; no trades",
                     "8219168": "Brown new-member report for 2021; has no transactions schedule",
                     "9105628": "Joyce letter amending 2013 report; the two trades it mentions repeat rows in his reports",
                     "9107804": "Joyce letter amending 2014 report; purchase dates only, no transactions schedule",
                     "9109834": "Joyce letter amending 2015 report; no transactions schedule"}

DATE = r"(?:\d{1,2}/\d{1,2}/\d{4}|(?i:monthly|quarterly|various|weekly|bi-?weekly|semi-?monthly|annually|daily))"
AMT = r"(?:\$[\d,]+\s*-(?:\s*\$[\d,]+)?|Over \$[\d,]+|Spouse/DC Over \$[\d,]+|\$[\d,]+\.\d\d)"  # exact amounts appear for trades under $1,001
TXT = r"(?P<tx>[PSE])(?:\s*\(partial\))?"
OWN = r"(?:(?P<owner>SP|JT|DC)\s+)?"
# PTR row: [owner] asset tx date notification_date amount
PTR_ROW = re.compile(rf"^{OWN}(?P<asset>.*?)\s*{TXT}\s+(?P<date>{DATE})\s+(?P<ndate>{DATE})\s+(?P<amt>{AMT})", re.I)
# Schedule B row: asset [owner] date tx amount
SB_ROW = re.compile(rf"^(?P<asset>.+?)\s+{OWN}(?P<date>{DATE})\s+{TXT}\s+(?P<amt>{AMT})", re.I)
# Detail lines: "F S: New", "S O: ...", "D: ...", "C: ...", "L: US" (small caps dropped), or spelled out in older PDFs
DETAIL = re.compile(r"^(?:[A-Z](?:\s+[A-Z])?|(?i:description|location|comments?|subholding of|filing status))\s*:\s")
# Column headers repeated at page breaks
SKIP = re.compile(r"^(id owner|asset owner|type( date)? gains|type\(s\)|gains >|\$200\?|\$1,000\?|filing id|\* (for|investment)|https://fd\.house)", re.I)


def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        subprocess.run(["curl", "-sfL", "--retry", "3", "-o", path, url], check=True)
    return path


def index_rows():
    for y in YEARS:
        z = fetch(f"{BASE}/financial-pdfs/{y}FD.zip", f"{ROOT}/data/raw/{y}FD.zip")
        with zipfile.ZipFile(z) as zf:
            root = ET.parse(io.BytesIO(zf.read(f"{y}FD.xml"))).getroot()
        for m in root:
            yield {c.tag: (c.text or "").strip() for c in m}


def member_filings():
    out, seen = defaultdict(list), set()
    for d in index_rows():
        if not d.get("StateDst", "").startswith("OH") or d["FilingType"] in ("C", "D", "W"):
            continue  # C/D/W are candidate filings, not member filings
        for dist, last, first, name, party in MEMBERS:
            if d["Last"].lower() == last.lower() and first.lower() in d["First"].lower() and d["DocID"] not in seen:
                seen.add(d["DocID"]); out[name].append(d)
    return out


def pdf_for(f):
    sub = "ptr-pdfs" if f["FilingType"] == "P" else "financial-pdfs"
    url = f"{BASE}/{sub}/{f['Year']}/{f['DocID']}.pdf"
    return url, fetch(url, f"{ROOT}/data/ptr_pdfs/{f['FilingType']}_{f['Year']}_{f['DocID']}.pdf")


def pdf_text(path):
    try:
        with pdfplumber.open(path) as p:
            return "\n".join(pg.extract_text() or "" for pg in p.pages).replace("\x00", "")
    except Exception:
        return ""


def parse_rows(lines, row_re):
    """Parse table rows; continuation lines extend the asset name or finish a wrapped amount."""
    rows, cur = [], None
    for raw in lines:
        line = re.sub(r"\s*gfedcb?\b", "", raw).strip()  # checkbox glyphs in older PDFs
        if not line or SKIP.match(line):
            continue
        m = row_re.match(line)
        if m:
            cur = {"asset": m["asset"].strip(), "owner": m["owner"] or "", "tx": m["tx"].upper(),
                   "partial": "(partial)" in line.lower(), "date": m["date"],
                   "ndate": m.groupdict().get("ndate") or "", "amt": m["amt"].strip(), "detail": {}, "open": True}
            rows.append(cur); continue
        if cur is None:
            continue
        if DETAIL.match(line):
            k, v = line.split(":", 1)
            cur["detail"][re.sub(r"\s", "", k).upper()] = v.strip(); cur["open"] = False
        elif cur["open"]:
            hi = re.search(r"\$[\d,]+", line)
            if cur["amt"].endswith("-") and hi:  # wrapped upper bound, at the start or end of the line
                cur["amt"] += " " + hi.group(0)
                rest = (line[:hi.start()] + line[hi.end():]).strip()
                if rest: cur["asset"] += " " + rest
            else:
                cur["asset"] += " " + line
    for r in rows:
        if re.search(r"\(partial\)", r["asset"], re.I):
            r["partial"] = True; r["asset"] = re.sub(r"\s*\(partial\)", "", r["asset"], flags=re.I)
        r["amt"] = re.sub(r"\s*-\s*", " - ", r["amt"]).strip()
        parts = r["asset"].rsplit("⇒", 1)
        if len(parts) == 2:  # annual reports put the account first: "IRA ⇒ Apple Inc. (AAPL)"
            r["detail"].setdefault("SO", parts[0].strip()); r["asset"] = parts[1].strip()
        code = re.search(r"\[(\w\w)\]", r["asset"])
        r["code"] = code.group(1) if code else ""
        r["asset"] = re.sub(r"\s*\[\w\w\]", "", r["asset"]).strip()
    return rows


def section(text, start_re, end_re, maxlen=200000):
    low = text.lower()
    m = re.search(start_re, low)
    if not m:
        return None
    e = re.search(end_re, low[m.end():])
    return text[m.end(): m.end() + (e.start() if e else maxlen)].splitlines()


def parse_ptr(text):
    lines = section(text, r"\$200\?", r"\* for the complete list|initial public offerings|certification")
    return parse_rows(lines or [], PTR_ROW)


def parse_schedule_b(text):
    # Newer PDFs drop small-caps letters ("S  B: T"); match both forms.
    lines = section(text, r"schedule b: transactions|\ns\s*b: t[^\n]*\n", r"schedule c:|\ns\s*c: e")
    return parse_rows(lines or [], SB_ROW)


def iso(d):
    if not re.match(r"\d", d):
        return d.capitalize()  # recurring trades are reported as "Monthly", "Quarterly" and so on
    return datetime.strptime(d, "%m/%d/%Y").date().isoformat()


def asset_key(asset):
    t = re.search(r"\(([A-Z][A-Z.\-]{0,6})\)", asset)
    return t.group(1) if t else re.sub(r"\W", "", asset.lower())[:16]


STRONG_FUND = r"\betf\b|\bfund\b|ishares|\bspdr\b|vanguard|invesco|powershares|proshares|wisdomtree|\bindex\b|xtrackers|select sector"
FUND_WORDS = r"fund|etf|index|trust|portfolio|ishares|vanguard|spdr|invesco|powershares|target|lifecycle|freedom|admiral|class [a-z]\b|shares\b|lp\b|l\.p\.|llc"


def asset_class(r):
    """Stock, Fund, Bond, Real estate or Other, from the filer's asset code or, on older filings, the name."""
    c, a, t = r.get("asset_code", ""), r["asset"], r.get("asset_type", "")
    if t in ("Stock", "Fund", "Bond", "Real estate", "Other"):
        return t
    if t == "Unit investment trust":
        return "Fund"
    if re.search(STRONG_FUND, a, re.I):  # filers sometimes code ETFs as stock [ST]
        return "Fund"
    if c in ("ST", "SA"):  # common stock, stock appreciation rights
        return "Stock"
    if c in ("EF", "MF", "HN", "PE", "OI", "FN", "IH", "ET") or (c in ("", "OT") and re.search(FUND_WORDS, a, re.I)):
        return "Fund"
    if c in ("GS", "CS", "AB", "DB", "CT", "MA") or re.search(r"treasury|bond|note|t-bill|cd\b|municipal", a, re.I):
        return "Bond"
    if c in ("RP", "RE") or re.search(r"\d+ .*(st|street|rd|road|ave|avenue|circle|dr|drive)\b", a, re.I):
        return "Real estate"
    if c == "" and re.search(r"\(([A-Z.]{1,6})\)|\b(inc|corp|corporation|co|company|plc|ltd|holdings|bancorp)\b\.?", a, re.I):
        return "Stock"
    return "Other"


def lo_hi(rng):
    n = [round(float(x.replace(",", ""))) for x in re.findall(r"\$([\d,]+(?:\.\d\d)?)", rng)]
    if len(n) == 1 and "." in rng:
        n = [n[0], n[0]]  # exact amount
    return (n[0] if n else "", n[1] if len(n) > 1 else "")


def main():
    fl_by_member = member_filings()
    filings_out, raw = [], []
    for dist, last, first, name, party in MEMBERS:
        fl = sorted(fl_by_member.get(name, []), key=lambda f: datetime.strptime(f["FilingDate"], "%m/%d/%Y"))
        for f in fl:
            url, path = pdf_for(f)
            text = pdf_text(path)
            readable = len(text.strip()) > 200
            ft = f["FilingType"]
            rows = []
            if readable and ft == "P":
                rows = parse_ptr(text)
            elif readable and ft in ("O", "A", "T"):
                rows = parse_schedule_b(text)
            filings_out.append({"member": name, "district": dist, "party": party, "doc_id": f["DocID"],
                                "filing_type": ft, "filing_type_name": TYPES.get(ft, ft), "year": f["Year"],
                                "filing_date": iso(f["FilingDate"]), "url": url, "text_readable": readable,
                                "trades_parsed": len(rows)})
            for r in rows:
                d = r["detail"]
                raw.append({"member": name, "district": dist, "party": party,
                            "transaction_date": iso(r["date"]),
                            "transaction_type": TX[r["tx"]] + (" (partial)" if r["partial"] else ""),
                            "asset": r["asset"], "asset_code": r["code"], "owner": r["owner"],
                            "amount_range": r["amt"], "notification_date": iso(r["ndate"]) if r["ndate"] else "",
                            "filing_type": TYPES[ft], "doc_id": f["DocID"], "filing_date": iso(f["FilingDate"]),
                            "report_year": f["Year"], "source_url": url,
                            "subholding_of": d.get("SO") or d.get("SUBHOLDINGOF", ""),
                            "description": d.get("D") or d.get("DESCRIPTION", ""),
                            "comment": d.get("C") or d.get("COMMENTS", d.get("COMMENT", "")),
                            "filing_status": d.get("FS", d.get("FILINGSTATUS", "")), "note": ""})
    for path in sorted(glob.glob(f"{ROOT}/data/manual_scanned_trades.csv") + glob.glob(f"{ROOT}/data/manual/*.csv")):
        for r in csv.DictReader(open(path)):
            m = next(m for m in MEMBERS if m[3] == r["member"])
            r.update(district=m[0], party=m[4], asset_code="", report_year=r["filing_date"][:4])
            raw.append(r)

    manual_docs = {r["doc_id"] for r in raw if "transcribed by hand" in r.get("note", "")}
    # Keep each trade once, from the earliest filing that reports it.
    raw.sort(key=lambda r: (r["filing_date"], r["doc_id"]))
    trades, occ = {}, Counter()
    for r in raw:
        tx = r["transaction_type"].split()[0]
        base = (r["member"], asset_key(r["asset"]), r["transaction_date"], tx, r["owner"] if r["owner"] in ("SP", "JT", "DC") else "")
        occ[base + (r["doc_id"],)] += 1
        key = base + (occ[base + (r["doc_id"],)],)  # same trade in two accounts in one filing stays as two rows
        if key in trades:
            t = trades[key]
            if r["doc_id"] != t["doc_id"] and r["doc_id"] not in t["also_reported_in"]:
                t["also_reported_in"] = (t["also_reported_in"] + " " + r["doc_id"]).strip()
            if r["filing_type"] == "Periodic Transaction Report":
                t["on_ptr"] = True
            continue
        r["also_reported_in"] = ""
        r["on_ptr"] = r["filing_type"] == "Periodic Transaction Report"
        trades[key] = r
    rows = list(trades.values())
    # Second pass: an annual-report trade with no exact match may still be on a PTR under a differently typed
    # name or ticker. Match on member, date and transaction type plus two shared name words.
    def words(a):
        return set(re.findall(r"[a-z]{3,}", a.lower())) - {"inc", "the", "class", "common", "stock", "corp", "company", "and"}
    GENERIC = {"corporation", "holdings", "group", "shares", "trust", "international", "financial", "energy",
               "capital", "fund", "realty", "technologies", "american", "national", "ordinary", "series", "select"}
    ptr_by = defaultdict(list)
    for r in rows:
        if r["filing_type"] == "Periodic Transaction Report":
            ptr_by[(r["member"], r["transaction_date"], r["transaction_type"].split()[0])].append(r)
    for r in [r for r in rows if not r["on_ptr"]]:
        for p in ptr_by.get((r["member"], r["transaction_date"], r["transaction_type"].split()[0]), []):
            sq = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
            same = (len(words(p["asset"]) & words(r["asset"])) >= 2 or sq(p["asset"])[:5] == sq(r["asset"])[:5]
                    or any(len(w) >= 5 for w in (words(p["asset"]) & words(r["asset"])) - GENERIC))
            if same and not p.get("_matched_" + r["doc_id"]):
                p["_matched_" + r["doc_id"]] = True
                p["also_reported_in"] = (p["also_reported_in"] + " " + r["doc_id"]).strip()
                r["_drop"] = True
                break
    rows = [r for r in rows if not r.get("_drop")]
    for r in rows:
        r["amount_low"], r["amount_high"] = lo_hi(r["amount_range"])
        r["asset_class"] = asset_class(r)
        m = next(m for m in MEMBERS if m[3] == r["member"])
        td = r["transaction_date"]
        flags = [r.get("note", "")] if r.get("note") else []
        if not td[:1].isdigit():
            flags.append("Recurring trade; the filing gives a frequency, not a date")
            r["in_office"] = ""
        else:
            r["in_office"] = td >= SWORN_IN[r["member"]]
            if td > r["filing_date"]:
                flags.append("Trade date is after the filing date; likely a typo in the filing")
            elif r["filing_type"] != "Periodic Transaction Report" and int(td[:4]) < int(r["report_year"]) - 1:
                flags.append("Trade date is years before the report year; likely a typo in the filing")
        if r["on_ptr"] and td[:1].isdigit():
            first_ptr = r["filing_date"] if r["filing_type"] == "Periodic Transaction Report" else ""
            if first_ptr:
                r["days_to_ptr"] = (datetime.fromisoformat(first_ptr) - datetime.fromisoformat(td)).days
        r["note"] = "; ".join(flags)
    rows.sort(key=lambda r: (r["member"], r["transaction_date"]))

    os.makedirs(f"{ROOT}/output", exist_ok=True)
    cols = ["member", "district", "party", "transaction_date", "in_office", "transaction_type", "asset", "asset_class",
            "asset_code", "owner", "amount_range", "amount_low", "amount_high", "notification_date", "filing_type",
            "doc_id", "filing_date", "also_reported_in", "on_ptr", "days_to_ptr", "subholding_of", "description",
            "comment", "filing_status", "source_url", "note"]
    with open(f"{ROOT}/output/ohio_house_trades.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    with open(f"{ROOT}/data/ohio_house_filings_index.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filings_out[0])); w.writeheader(); w.writerows(filings_out)

    # Per-member summary: trades made while in office, from January 2013 (when Beatty took office) on
    asof = max(f["filing_date"] for f in filings_out)
    summ = []
    for dist, last, first, name, party in MEMBERS:
        start = max(SWORN_IN[name], "2013-01-01")
        tr = [r for r in rows if r["member"] == name and r["transaction_date"][:1].isdigit()
              and start <= r["transaction_date"] <= asof]
        rec = [r for r in rows if r["member"] == name and not r["transaction_date"][:1].isdigit()]
        fo = [f for f in filings_out if f["member"] == name]
        yrs = (datetime.fromisoformat(asof) - datetime.fromisoformat(start)).days / 365.25
        st = [r for r in tr if r["asset_class"] == "Stock"]
        summ.append({"district": dist, "member": name, "party": party, "counted_from": start,
                     "years_counted": round(yrs, 1),
                     "ptr_filings": sum(f["filing_type"] == "P" and f["filing_date"] >= start for f in fo),
                     "trades": len(tr), "trades_per_year": round(len(tr) / yrs, 1),
                     "stock_trades": len(st), "fund_trades": sum(r["asset_class"] == "Fund" for r in tr),
                     "bond_trades": sum(r["asset_class"] == "Bond" for r in tr),
                     "real_estate_trades": sum(r["asset_class"] == "Real estate" for r in tr),
                     "other_trades": sum(r["asset_class"] == "Other" for r in tr),
                     "recurring_entries": len(rec),
                     "stock_trades_on_ptr": sum(bool(r["on_ptr"]) for r in st),
                     "stock_trades_annual_only": sum(not r["on_ptr"] for r in st),
                     "ptr_trades_over_45_days": sum(isinstance(r.get("days_to_ptr"), int) and r["days_to_ptr"] > 45 for r in tr),
                     "min_total_value": sum(int(r["amount_low"] or 0) for r in tr),
                     "first_trade": min((r["transaction_date"] for r in tr), default=""),
                     "last_trade": max((r["transaction_date"] for r in tr), default=""),
                     "scanned_filings_unread": sum(not f["text_readable"] and f["filing_type"] in "POAT"
                                                   and f["filing_date"] >= "2014-01-01"  # filings before 2014 cover 2012 or earlier
                                                   and f["doc_id"] not in manual_docs and f["doc_id"] not in SCANNED_NO_TRADES
                                                   for f in fo)})
    with open(f"{ROOT}/output/ohio_house_summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summ[0])); w.writeheader(); w.writerows(summ)
    for s in summ:
        print(s)


if __name__ == "__main__":
    main()
