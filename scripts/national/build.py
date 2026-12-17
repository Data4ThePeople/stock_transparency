"""Combine House and Senate filings into one trade list for every member of the 119th Congress.

Inputs:
  - data/national/members.csv, house_filings.csv (scripts/national/roster.py)
  - data/national/parsed/house/*.json (scripts/national/house_fetch.py)
  - data/national/senate_filings.csv, senate_trades_raw.csv (scripts/national/senate_fetch.py)
  - data/manual/*.csv and data/manual_scanned_trades.csv: scanned Ohio filings transcribed from the page images by an AI model
  - data/national/scanned/*.json and senate_scanned/*.json: other scanned paper PTRs, read by
    scripts/national/scan_read.py (OCR for the text, ink in each box for the X marks)

Method (the same as the Ohio build, scripts/build_delegation.py):
  - Each trade is kept once, from the earliest filing that reports it. A trade on an annual
    report that matches one on a periodic transaction report (PTR) is counted once.
  - A trade is "in office" when its date falls inside one of the member's terms, House or Senate.
  - Counts in the summary cover trades in office from January 1, 2013 on.

Writes output/national/trades.csv.gz, output/national/members.csv and output/national/filings.csv.

Usage: python3 scripts/national/build.py
"""
import csv, glob, gzip, json, os, re, sys
from collections import Counter, defaultdict
from datetime import datetime, date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from build_delegation import TX, TYPES, DATE, STRONG_FUND, asset_key, asset_class, lo_hi, iso, SCANNED_NO_TRADES

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA, OUT = f"{ROOT}/data/national", f"{ROOT}/output/national"
START = "2013-01-01"
PTR = "Periodic Transaction Report"
SEN_OWNER = {"Self": "", "Spouse": "SP", "Joint": "JT", "Child": "DC", "Dependent Child": "DC"}


def sen_class(t):
    t = (t or "").lower()
    if "option" in t or "non-public" in t:
        return "Other"
    if "stock" in t:
        return "Stock"
    if "fund" in t or "exchange traded" in t:
        return "Fund"
    if "bond" in t or "municipal" in t or "government" in t:
        return "Bond"
    if "real estate" in t:
        return "Real estate"
    return ""


def sen_date(d):
    try:
        return datetime.strptime(d.strip(), "%m/%d/%Y").date().isoformat()
    except ValueError:
        return d.strip()


def house_rows(members):
    raw, filings = [], []
    for f in csv.DictReader(open(f"{DATA}/house_filings.csv")):
        p = f"{DATA}/parsed/house/{f['doc_id']}.json"
        if not os.path.exists(p):
            continue
        j = json.load(open(p))
        ft = f["filing_type"]
        filings.append({"bioguide": f["bioguide"], "chamber": "House", "doc_id": f["doc_id"],
                        "filing_type": TYPES.get(ft, ft), "filing_date": iso(f["filing_date"]), "year": f["year"],
                        "url": j.get("url", ""), "readable": j.get("readable", False),
                        "trades_parsed": len(j.get("rows", []))})
        for r in j.get("rows", []):
            d = r.get("detail", {})
            raw.append({"bioguide": f["bioguide"], "chamber": "House", "transaction_date": iso(r["date"]),
                        "transaction_type": TX[r["tx"]] + (" (partial)" if r["partial"] else ""),
                        "asset": r["asset"], "asset_code": (r["code"] or "").upper(), "owner": (r["owner"] or "").upper(),
                        "amount_range": r["amt"], "filing_type": TYPES.get(ft, ft), "doc_id": f["doc_id"],
                        "filing_date": iso(f["filing_date"]), "report_year": f["year"], "source_url": j["url"],
                        "description": d.get("D") or d.get("DESCRIPTION", ""),
                        "comment": d.get("C") or d.get("COMMENTS", d.get("COMMENT", "")), "note": ""})
    # Scanned Ohio filings transcribed by hand
    oh = {m["last"]: m["bioguide"] for m in members.values() if m["state"] == "OH" and m["house_start"]}
    for path in sorted(glob.glob(f"{ROOT}/data/manual_scanned_trades.csv") + glob.glob(f"{ROOT}/data/manual/*.csv")):
        for r in csv.DictReader(open(path)):
            raw.append({**r, "bioguide": oh[r["member"].split()[-1]], "chamber": "House", "asset_code": "",
                        "report_year": r["filing_date"][:4], "owner": r["owner"] if r["owner"] in ("SP", "JT", "DC") else "",
                        "scan_grade": "B"})
    return raw, filings


def senate_rows():
    raw, filings = [], []
    for f in csv.DictReader(open(f"{DATA}/senate_filings.csv")):
        if f["kind"] in ("ptr", "annual", "paper"):
            ft = PTR if f["kind"] == "ptr" else ("Paper filing" if f["kind"] == "paper" else "Annual Report")
            filings.append({"bioguide": f["bioguide"], "chamber": "Senate", "doc_id": f["report_id"], "filing_type": ft,
                            "filing_date": f["filing_date"], "year": f["filing_date"][:4], "url": f["url"],
                            "readable": f["readable"] == "True", "trades_parsed": int(f["rows"] or 0),
                            "title": f["title"]})
    # Report year from the title ("Annual Report for CY 2019"), so a report filed late is not read
    # as listing trades from years before its report year
    cy = {}
    for f in csv.DictReader(open(f"{DATA}/senate_filings.csv")):
        m = re.search(r"CY (\d{4})", f["title"])
        if m:
            cy[f["report_id"]] = str(int(m.group(1)) + 1)
    for r in csv.DictReader(open(f"{DATA}/senate_trades_raw.csv")):
        tt = (r.get("Type") or r.get("Transaction Type") or "").strip()
        if not tt:
            continue
        kind = "Exchange" if tt.startswith("Exchange") else ("Purchase" if tt.startswith("Purchase") else "Sale")
        name, tick = r["Asset Name"].strip(), (r.get("Ticker") or "").strip()
        asset = f"{name} ({tick})" if tick and tick != "--" and f"({tick})" not in name else name
        raw.append({"bioguide": r["bioguide"], "chamber": "Senate", "transaction_date": sen_date(r["Transaction Date"]),
                    "transaction_type": kind + (" (partial)" if "Partial" in tt else ""), "asset": asset,
                    "asset_code": "", "asset_type": sen_class(r.get("Asset Type")),
                    "owner": SEN_OWNER.get(r.get("Owner", "").strip(), ""), "amount_range": r["Amount"].strip(),
                    "filing_type": PTR if r["kind"] == "ptr" else "Annual Report", "doc_id": r["report_id"],
                    "filing_date": r["filing_date"], "report_year": cy.get(r["report_id"], r["filing_date"][:4]), "source_url": r["url"],
                    "description": "", "comment": (r.get("Comment") or r.get("Comments") or "").replace("--", "").strip(),
                    "note": ""})
    return raw, filings


MERGED = re.compile(r"^(?:(SP|JT|DC)\s+)?(" + DATE + r")\s+([PSE])(?:\s*\(partial\))?\s+(\$[\d,]+(?:\.\d\d)?)\s+(.+)$")


ACCT_PREFIX = re.compile(r"^\d{6,}\s+(?:(SP|JT|DC)\s+)?(.+)$")


def fix_prefix(r):
    """Some filings print an account or line number and the owner code ahead of the asset name
    ("2000076738 SP Albemarle Corporation (ALB)"). Move the owner code to the owner field."""
    m = ACCT_PREFIX.match(r["asset"])
    if m:
        r["asset"] = m.group(2)
        r["owner"] = r["owner"] or m.group(1) or ""


def drop_amended_repeats(rows):
    """A later filing (often an amendment) can repeat trades already kept from an earlier one,
    sometimes adding an owner code the first left blank, so the first pass keeps both. Within a
    member, asset (by ticker), date, type and amount, keep the rows of the one filing that lists
    the trade most often (the earliest if tied) and list the other filings in also_reported_in.
    A row with a blank owner joins the group with an owner code when there is exactly one."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["bioguide"], tick_key(r["asset"]), r["transaction_date"], r["transaction_type"].split()[0],
                r["amount_range"], r["owner"])].append(r)
    by_trade = defaultdict(list)
    for k in groups:
        if k[5]:
            by_trade[k[:5]].append(k)
    for k in [k for k in groups if k[5] == ""]:
        coded = by_trade.get(k[:5], [])
        if len(coded) == 1:
            groups[coded[0]] += groups.pop(k)
    keep = []
    for g in groups.values():
        docs = defaultdict(list)
        for r in g:
            docs[r["doc_id"]].append(r)
        if len(docs) == 1:
            keep += g
            continue
        best = max(docs.values(), key=lambda d: (len(d), -min(datetime.fromisoformat(x["filing_date"]).toordinal() for x in d)))
        owner = next((r["owner"] for r in g if r["owner"]), "")
        other = " ".join(sorted(d for d in docs if d != best[0]["doc_id"]))
        for r in best:
            r["owner"] = r["owner"] or owner
            r["on_ptr"] = r["on_ptr"] or any(x["on_ptr"] for x in g)
            r["also_reported_in"] = " ".join(dict.fromkeys((r["also_reported_in"] + " " + other).split()))
        keep += best
    return keep


def drop_scan_repeats(rows):
    """Drop a scanned line when an electronic filing by the same member reports the same trade
    (date, type, amount and a similar name). The electronic copy is the more reliable."""
    sq = lambda x: re.sub(r"[^a-z]", "", x.lower())
    elec = defaultdict(list)
    for r in rows:
        if not r.get("scan_grade"):
            elec[(r["bioguide"], r["transaction_date"], r["transaction_type"].split()[0], r["amount_range"])].append(sq(r["asset"]))
    keep = []
    for r in rows:
        if r.get("scan_grade"):
            names = elec.get((r["bioguide"], r["transaction_date"], r["transaction_type"].split()[0], r["amount_range"]), [])
            if any(n[:6] == sq(r["asset"])[:6] for n in names):
                continue
        keep.append(r)
    return keep


def fix_merged(r):
    """Some older annual reports list small trades as "owner date type $amount asset" on one line,
    which the parser reads as the asset name of the row before. Read that line as its own trade."""
    m = MERGED.match(r["asset"])
    if not m:
        return
    own, d, tx, amt, asset = m.groups()
    r.update(owner=own or "", transaction_date=iso(d), transaction_type=TX[tx], amount_range=amt, asset=asset,
             note="Read from a line that mixed two entries; check the filing")


def tick_key(asset):
    """asset_key, but a ticker in mixed case from garbled PDF text ("(AlB)") matches "(ALB)"."""
    t = re.search(r"\(([A-Za-z][A-Za-z.\-]{0,6})\)\s*$", asset)
    return t.group(1).upper() if t else asset_key(asset)


def dedupe(raw):
    """Keep each trade once, from the earliest filing that reports it (as in build_delegation.py)."""
    raw.sort(key=lambda r: (r["filing_date"], r["doc_id"]))
    trades, occ = {}, Counter()
    for r in raw:
        tx = r["transaction_type"].split()[0]
        base = (r["bioguide"], tick_key(r["asset"]), r["transaction_date"], tx, r["owner"])
        occ[base + (r["doc_id"],)] += 1
        key = base + (occ[base + (r["doc_id"],)],)
        if key in trades:
            t = trades[key]
            if r["doc_id"] != t["doc_id"] and r["doc_id"] not in t["also_reported_in"]:
                t["also_reported_in"] = (t["also_reported_in"] + " " + r["doc_id"]).strip()
            if r["filing_type"] == PTR:
                t["on_ptr"] = True
            continue
        r["also_reported_in"] = ""
        r["on_ptr"] = r["filing_type"] == PTR
        trades[key] = r
    rows = list(trades.values())

    def words(a):
        return set(re.findall(r"[a-z]{3,}", a.lower())) - {"inc", "the", "class", "common", "stock", "corp", "company", "and"}
    GENERIC = {"corporation", "holdings", "group", "shares", "trust", "international", "financial", "energy",
               "capital", "fund", "realty", "technologies", "american", "national", "ordinary", "series", "select"}
    sq = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    ptr_by = defaultdict(list)
    for r in rows:
        if r["filing_type"] == PTR:
            ptr_by[(r["bioguide"], r["transaction_date"], r["transaction_type"].split()[0])].append(r)
    for r in [r for r in rows if not r["on_ptr"]]:
        for p in ptr_by.get((r["bioguide"], r["transaction_date"], r["transaction_type"].split()[0]), []):
            same = (len(words(p["asset"]) & words(r["asset"])) >= 2 or sq(p["asset"])[:5] == sq(r["asset"])[:5]
                    or any(len(w) >= 5 for w in (words(p["asset"]) & words(r["asset"])) - GENERIC))
            if same and not p.get("_m_" + r["doc_id"]):
                p["_m_" + r["doc_id"]] = True
                p["also_reported_in"] = (p["also_reported_in"] + " " + r["doc_id"]).strip()
                r["_drop"] = True
                break
    return [r for r in rows if not r.get("_drop")]


NOT_ONE_COMPANY = (r"\betf\b|\bfunds?\b|\bfds?\b|ishares|\bspdr\b|vanguard|invesco|powershares|proshares|wisdomtree|"
                   r"\bindex\b|xtrackers|select sector|money market|portfol|\btiaa\b|\bcref\b|annuit|admiral|instl|"
                   r"lifetime|target (date|retirement)|\bl\.?p\.?$|\bl\.?p\b|\bllc\b|partners|treas|bond|munic|\bnotes?\b|"
                   r"option|\bcall\b|\bput\b|warrant|rights|units?\b|preferred|\bpfd\b|\bcl [a-z] shs\b|[A-Za-z]{4}[Xx]\)?\s*$|"
                   r"^[A-Z]{4}X\b|first trust|investment company|\bacc(oun)?t\b|\bsep\b|\bshs\b")


def company(r):
    """A single company's shares that the filer's code (or no code) left as Fund or Other:
    a broker's "CMN" (common stock) label, or a company suffix or share class, with no fund,
    bond, partnership or option words. Only for rows with no asset code or a garbled one."""
    if r.get("asset_code") not in ("", "ST") or r.get("asset_type"):
        return False
    a = r["asset"]
    if "CMN" in a and not re.search(r"\betf\b|\bfunds?\b|\bfds?\b|ishares|spdr|vanguard|proshares|invesco", a, re.I):
        return True
    if re.search(NOT_ONE_COMPANY, a, re.I):
        return False
    return bool(re.search(r"\b(inc|corp|corporation|company|plc|ltd|n\.?v|s\.?a|ag|adr|ads|depositary|"
                          r"common (stock|shares)|class [a-c])\b\.?", a, re.I))


OWNER_OCR = {"SP": "SP", "S": "SP", "P": "SP", "DC": "DC", "D": "DC", "C": "DC", "JT": "JT", "J": "JT", "T": "JT"}


def real_asset(a):
    """At least three letters, and not the form's printed example line (Mega Corp)."""
    return sum(c.isalpha() for c in a) >= 3 and not re.search(r"example|mega\s*corp", a, re.I)


def one_line(a):
    """Not two form lines read as one: a broker statement name ends in "CMN" (common stock),
    so two of them in one asset name means two lines merged and one trade lost."""
    return len(re.findall(r"CMN\b|CMN(?=[A-Z]*$)", a)) < 2 and not re.search(r"CMN\s+\S*(INC|CORP|COMPANY|COMMONSTOCK)", a)


def ok_date(d, filed):
    """A real date, not after the filing date and not more than a year before it. A periodic
    report is due within 45 days, so a scanned date over a year old is most often a misread year."""
    try:
        gap = (datetime.fromisoformat(filed) - datetime.fromisoformat(d)).days
        return 0 <= gap <= 365
    except (ValueError, TypeError):
        return False


def scan_grade(r, chamber):
    """Confidence grade for a line read by computer from a scanned form. Rules set
    against a hand check of 449 lines on 40 random pages (README, "Scanned filings").
    None means the line is left out."""
    conf = r.get("ocr_conf", 0)
    if chamber == "Senate":
        return "B"          # Senate form and letter lines: no per-line OCR score
    if conf == 0:
        return None         # House pages read by column headings: 8 of 14 checked lines wrong
    a = r["amt_ink"]
    stray = sum(1 for i, x in enumerate(a) if i != a.index(max(a)) and x >= 0.005)
    if stray >= 2:
        return None         # ink in several amount cells, as where a ruled line runs through the row
    if conf < 0.8 or stray:
        return "C"
    if conf < 0.9 or r["owner"].strip() not in OWNER_OCR:
        return "B"          # includes a blank owner box: self, or a code the reader missed
    return "A"


def scanned_rows(filings, chamber, folder, skip):
    """Rows read from scanned paper PTRs. Keeps only rows read cleanly: an asset name,
    one trade-type mark and one amount mark. Other rows are skipped and counted in
    ocr_rows_skipped; a filing with no clean rows stays counted as unread."""
    from scan_names import fix
    by_doc = {f["doc_id"]: f for f in filings}
    raw = []
    for p in sorted(glob.glob(f"{DATA}/{folder}/*.json")):
        j = json.load(open(p))
        f = by_doc.get(j["doc_id"])
        if not f or j["doc_id"] in skip or j.get("error"):
            continue
        clean = [r for r in j["rows"] if real_asset(r["asset"]) and one_line(r["asset"]) and not r["flags"]
                 and ok_date(r["date"], f["filing_date"]) and scan_grade(r, chamber)]
        f["ocr_rows"] = len(clean)
        f["ocr_rows_skipped"] = len(j["rows"]) - len(clean)
        f["ocr_pages_failed"] = sum(bool(q["problem"]) for q in j["pages"])
        # Pages where lines were found but none could be used. The reader can also miss lines
        # on such a page without seeing them, so the filing may hold more trades than skipped.
        f["ocr_pages_unused"] = len({r["page"] for r in j["rows"]} - {r["page"] for r in clean})
        if clean:   # a filing with no clean rows stays counted as unread
            f["readable"] = "ocr"
        for r in clean:
            lead = re.match(r"^(SP|JT|DC)\s+(.+)$", r["asset"])
            if lead:   # owner code read into the name column
                r = {**r, "asset": lead.group(2), "owner": r["owner"].strip() or lead.group(1)}
            name, fixed = fix(r["asset"])
            notes = ["Scanned paper form; read by OCR"]
            if fixed:
                notes.append(f"OCR text: {r['asset']}")
            amt = r["amount"]
            if r.get("k_ink", 0) > 0.03:
                notes.append("spouse or child asset over $1,000,000 box marked")
            raw.append({"bioguide": f["bioguide"], "chamber": chamber, "transaction_date": r["date"],
                        "transaction_type": r["type"], "asset": name, "asset_code": "",
                        "owner": OWNER_OCR.get(r["owner"], ""), "amount_range": amt,
                        "filing_type": f["filing_type"] if f["filing_type"] != "Paper filing" else PTR,
                        "doc_id": f["doc_id"], "filing_date": f["filing_date"],
                        "report_year": f["filing_date"][:4], "source_url": f["url"],
                        "description": "", "comment": "", "note": "; ".join(notes),
                        "scan_grade": scan_grade(r, chamber)})
    return raw


def transcribed_rows(filings):
    """Senate paper PTRs the reader could not handle, transcribed from the page images
    by an AI model (data/national/senate_transcribed.csv)."""
    path = f"{DATA}/senate_transcribed.csv"
    if not os.path.exists(path):
        return []
    by_doc = {f["doc_id"]: f for f in filings}
    raw = []
    for r in csv.DictReader(open(path)):
        f = by_doc.get(r["doc_id"])
        if not f or not r["transaction_date"]:
            continue
        f["readable"] = "ocr"
        notes = ["Scanned paper form; transcribed from the page image by an AI model"]
        if r["account"]:
            notes.append(f"held in {r['account']}")
        if r["note"]:
            notes.append(r["note"])
        amt = r["amount_range"].replace(" (spouse or child asset)", "")
        raw.append({"bioguide": f["bioguide"], "chamber": "Senate", "transaction_date": r["transaction_date"],
                    "transaction_type": r["transaction_type"], "asset": r["asset"], "asset_code": "",
                    "owner": r["owner"], "amount_range": amt, "filing_type": PTR, "doc_id": f["doc_id"],
                    "filing_date": f["filing_date"], "report_year": f["filing_date"][:4], "source_url": f["url"],
                    "description": "", "comment": "", "note": "; ".join(notes), "scan_grade": "B"})
    return raw


def main():
    os.makedirs(OUT, exist_ok=True)
    members = {m["bioguide"]: m for m in csv.DictReader(open(f"{DATA}/members.csv"))}
    hr, hf = house_rows(members)
    sr, sf = senate_rows()
    hand = {r["doc_id"] for r in hr if "transcribed by hand" in r.get("note", "")}
    hr += scanned_rows(hf, "House", "scanned", hand | set(SCANNED_NO_TRADES))
    sr += scanned_rows(sf, "Senate", "senate_scanned", set())
    sr += transcribed_rows(sf)
    filings = hf + sf
    asof = max(f["filing_date"] for f in filings)
    for r in hr:
        fix_prefix(r)
        fix_merged(r)
    # The printed example line on paper forms ("Mega Corp"), wherever it was read or transcribed
    rows = drop_amended_repeats(drop_scan_repeats([r for r in dedupe(hr + sr) if not re.search(r"mega\s*corp", r["asset"], re.I)]))
    for r in rows:
        m = members[r["bioguide"]]
        spans = json.loads(m["spans"])
        r["amount_low"], r["amount_high"] = lo_hi(r["amount_range"])
        r["asset_class"] = asset_class(r)
        if r["asset_class"] in ("Fund", "Other") and company(r):
            r["asset_class"] = "Stock"
        # Mutual funds coded as stock: five- or six-letter tickers ending in X, fund words in the
        # name, or retirement accounts (TIAA, CREF, annuities)
        if r["asset_class"] == "Stock" and re.search(r"[(\s-]\s*[A-Za-z]{4,5}[Xx]\)?\s*$|money market|\bfds?\b|\bfund\b|portfol|\btiaa\b|\bcref\b|annuit|variable account",
                                                    r["asset"], re.I):
            r["asset_class"] = "Fund"
        # ETFs filed under the Senate's "Stock" asset type, and options written as "XYZ CALL" or "PUT"
        if r["asset_class"] == "Stock" and re.search(STRONG_FUND, r["asset"], re.I):
            r["asset_class"] = "Fund"
        if r["asset_class"] == "Stock" and re.search(r"\b(calls?|puts?|options?)\b", r["asset"], re.I):
            r["asset_class"] = "Other"
        # Bank-issued structured notes (autocallable, market-linked) are not shares of the bank
        if re.search(r"autocallable|structured|market[- ]linked|contingent (coupon|income)|buffered|trigger (pls|notes?|autocallable)",
                     r["asset"] + " " + r.get("comment", ""), re.I):
            r["asset_class"] = "Other"
        td = r["transaction_date"]
        flags = [r["note"]] if r.get("note") else []
        if not td[:1].isdigit():
            flags.append("Recurring trade; the filing gives a frequency, not a date")
            r["in_office"] = ""
        else:
            r["in_office"] = any(a <= td < b for a, b in spans)
            if td > r["filing_date"]:
                flags.append("Trade date is after the filing date; likely a typo in the filing")
            elif r["filing_type"] != PTR and int(td[:4]) < int(r["report_year"]) - 1:
                flags.append("Trade date is years before the report year; likely a typo in the filing")
            if r["filing_type"] == PTR:
                r["days_to_ptr"] = (datetime.fromisoformat(r["filing_date"]) - datetime.fromisoformat(td)).days
        r["note"] = "; ".join(flags)
    rows.sort(key=lambda r: (r["bioguide"], r["transaction_date"]))
    cols = ["bioguide", "chamber", "transaction_date", "in_office", "transaction_type", "asset", "asset_class",
            "asset_code", "owner", "amount_range", "amount_low", "amount_high", "filing_type", "doc_id", "filing_date",
            "also_reported_in", "on_ptr", "days_to_ptr", "description", "comment", "source_url", "note", "scan_grade"]
    with gzip.open(f"{OUT}/trades.csv.gz", "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    fcols = ["bioguide", "chamber", "doc_id", "filing_type", "filing_date", "year", "url", "readable", "trades_parsed", "ocr_rows", "ocr_rows_skipped", "ocr_pages_failed", "ocr_pages_unused", "title"]
    with open(f"{OUT}/filings.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fcols, extrasaction="ignore"); w.writeheader(); w.writerows(filings)

    manual = {r["doc_id"] for r in hr if "transcribed by hand" in r.get("note", "")}
    by = defaultdict(list)
    for r in rows:
        by[r["bioguide"]].append(r)
    fby = defaultdict(list)
    for f in filings:
        fby[f["bioguide"]].append(f)
    summ = []
    for b, m in members.items():
        spans = [(max(a, START), min(e, asof)) for a, e in json.loads(m["spans"]) if e > START and a < asof]
        days = sum((date.fromisoformat(e) - date.fromisoformat(a)).days for a, e in spans)
        tr = [r for r in by[b] if r["in_office"] is True and START <= r["transaction_date"] <= asof]
        st = [r for r in tr if r["asset_class"] == "Stock"]
        fo = fby[b]
        summ.append({**{k: m[k] for k in ("bioguide", "name", "state", "chamber", "district", "party", "current", "left_office")},
                     "years_counted": round(days / 365.25, 1),
                     "ptr_filings": sum(f["filing_type"] == PTR and f["filing_date"] >= START for f in fo),
                     "trades": len(tr), "stock_trades": len(st),
                     "fund_trades": sum(r["asset_class"] == "Fund" for r in tr),
                     "bond_trades": sum(r["asset_class"] == "Bond" for r in tr),
                     "other_trades": sum(r["asset_class"] in ("Other", "Real estate") for r in tr),
                     "stock_trades_annual_only": sum(not r["on_ptr"] for r in st),
                     "ptr_trades_over_45_days": sum(r.get("days_to_ptr", 0) > 45 for r in tr),
                     "min_total_value": sum(int(r["amount_low"] or 0) for r in tr),
                     "first_trade": min((r["transaction_date"] for r in tr), default=""),
                     "last_trade": max((r["transaction_date"] for r in tr), default=""),
                     "scanned_filings_ocr": sum(f["readable"] == "ocr" for f in fo),
                     "scanned_filings_ocr_partial": sum(f["readable"] == "ocr" and f.get("ocr_rows_skipped", 0) > 0 for f in fo),
                     "scanned_rows_skipped": sum(f.get("ocr_rows_skipped", 0) for f in fo),
                     "scanned_filings_unread": sum(not f["readable"] and f["filing_date"] >= "2014-01-01"
                                                   and f["filing_type"] in (PTR, "Annual Report", "Amendment", "Termination report", "Paper filing")
                                                   and f["doc_id"] not in manual and f["doc_id"] not in SCANNED_NO_TRADES
                                                   for f in fo)})
    with open(f"{OUT}/members.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summ[0])); w.writeheader(); w.writerows(summ)
    print(len(rows), "trades;", sum(s["trades"] for s in summ), "in office since 2013;", len(filings), "filings; as of", asof)
    for s in sorted(summ, key=lambda s: -s["trades"])[:15]:
        print(f"  {s['name']:28} {s['state']} {s['chamber']:6} {s['trades']:6} stock {s['stock_trades']:5} unread {s['scanned_filings_unread']}")


if __name__ == "__main__":
    main()
