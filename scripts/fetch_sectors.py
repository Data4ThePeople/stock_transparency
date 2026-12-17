"""Look up the industry (SEC SIC code) of every company whose stock the Ohio House delegation traded.

Sources (SEC EDGAR):
  - https://www.sec.gov/files/company_tickers.json: ticker, company name and CIK
  - https://data.sec.gov/submissions/CIK##########.json: SIC code and description

Tickers come from the asset name on the filing, "(AAPL)". Assets without a ticker are matched
to an SEC company name when the cleaned names are identical. Tickers no longer listed (merged or
delisted companies) are left without an industry and counted.

Writes data/sectors/stock_sic.csv. The contact address for the SEC's required User-Agent header
comes from D4TP_CONTACT_EMAIL in the central .env.

The SEC's full name list (cik-lookup-data.txt) covers companies no longer listed.

Usage: python3 scripts/fetch_sectors.py [trades.csv.gz out.csv]   (no arguments: Ohio files)
"""
import csv, json, os, re, subprocess, sys, time, gzip

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
from d4tp_env import load_env, get_key

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/data/sectors"


def get(url, path, ua):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        r = subprocess.run(["curl", "-sfL", "--retry", "3", "-A", ua, "-o", path, url])
        time.sleep(0.15)  # SEC asks for no more than 10 requests a second
        if r.returncode:
            return None
    return path


# Short or abbreviated names written on paper forms, mapped to the name the SEC uses
ALIASES = {"cvs": "CVS HEALTH CORP", "cameron intl": "CAMERON INTERNATIONAL CORP", "cognizant tech": "COGNIZANT TECHNOLOGY SOLUTIONS CORP",
           "mellanox tech": "MELLANOX TECHNOLOGIES, LTD.", "chart industry": "CHART INDUSTRIES INC",
           "chicago bridge + iron co.": "CHICAGO BRIDGE & IRON CO N V", "chicago bridge & iron co.": "CHICAGO BRIDGE & IRON CO N V",
           "comcast corp. cl a": "COMCAST CORP", "cbs corp cl b": "CBS CORP", "google class c": "GOOGLE INC",
           "google inc-old": "GOOGLE INC", "biogen idec inc": "BIOGEN IDEC INC.", "express scripts holding co.": "EXPRESS SCRIPTS HOLDING CO",
           "quanta": "QUANTA SERVICES INC", "citrix": "CITRIX SYSTEMS INC", "d r horton inc": "HORTON D R INC /DE/",
           "d r horton inc.": "HORTON D R INC /DE/", "estee lauder": "ESTEE LAUDER COMPANIES INC",
           "philip morris": "PHILIP MORRIS INTERNATIONAL INC.", "philip morris int'l": "PHILIP MORRIS INTERNATIONAL INC.",
           "potash": "POTASH CORP OF SASKATCHEWAN INC", "pulte group": "PULTEGROUP INC/MI/", "pultegroup inc": "PULTEGROUP INC/MI/",
           "qualcomm": "QUALCOMM INC/DE", "ocwen": "OCWEN FINANCIAL CORP", "walter inv": "WALTER INVESTMENT MANAGEMENT CORP",
           "whiting petroleum corporation (wll) * as": "WHITING PETROLEUM CORP",
           "golub capital bdc, inc. (gbdc)": "GOLUB CAPITAL BDC, INC.",
           "horizon therapeutics public limited comp": "HORIZON THERAPEUTICS PUBLIC LTD CO",
           "compania de minas buenaventura s.a. ads": "COMPANIA DE MINAS BUENAVENTURA SAA",
           "north star realty fin corp": "NORTHSTAR REALTY FINANCE CORP.",
           "north star asset mgmt group": "NORTHSTAR ASSET MANAGEMENT GROUP INC.",
           "northstar asset mgmt group": "NORTHSTAR ASSET MANAGEMENT GROUP INC."}


def clean(name):
    n = re.sub(r"\s/[a-z]{2,3}/\s*$", "", name.lower().strip())  # SEC state suffixes like "/PA/"
    n = re.sub(r"\b(adr|ads|cl [a-z]|series [a-z])\b", "", n)
    n = re.sub(r"\(.*?\)|\[.*?\]", "", n)
    n = re.sub(r"\b(inc|corp|corporation|co|company|plc|ltd|the|common|stock|class [a-z]|ordinary|shares|com|new)\b\.?", "", n)
    return re.sub(r"[^a-z0-9]", "", n)


SUFFIX = re.compile(r"(INCORPORATED|INC|CORPORATION|CORP|COMPANY|COMPANIES|CO|PLC|LTD|NV|SA|LLC|THE|NEW|DE|"
                    r"CLASS[A-C]|CL[A-C]|COMMON|STOCK|SHARES|ORD|ADR|ADS|SPONSORED|VOTING|SERIES[A-C])$")


def squeeze(name):
    """Scanned broker statements print names with the spaces lost ("STRYKERCORPCMN"). Letters and
    digits only, without the "CMN" (common stock) label or trailing company suffixes."""
    n = re.sub(r"\s/[A-Z]{2,3}/\s*$", "", name.upper().strip())
    n = re.sub(r"^THE", "", re.sub(r"[^A-Z0-9]", "", n.split("CMN")[0])).replace("INTERNATIONAL", "INTL")
    while True:
        m = SUFFIX.search(n)
        if not m or m.start() < 4:
            return n
        n = n[:m.start()]


def main():
    load_env(ROOT)
    ua = f"Data4ThePeople research {get_key('D4TP_CONTACT_EMAIL')}"
    tick = json.load(open(get("https://www.sec.gov/files/company_tickers.json", f"{OUT}/company_tickers.json", ua)))
    by_ticker = {v["ticker"].upper(): v for v in tick.values()}
    by_name = {}
    for v in tick.values():
        by_name.setdefault(clean(v["title"]), v)

    by_squeeze = {}
    for v in tick.values():
        by_squeeze.setdefault(squeeze(v["title"]), v)
    all_names = {}
    for line in open(f"{OUT}/cik-lookup-data.txt", encoding="latin-1"):
        parts = line.rstrip("\n").rsplit(":", 2)
        if len(parts) == 3 and parts[0]:
            all_names.setdefault(clean(parts[0]), []).append(parts[1])
            all_names.setdefault("~" + squeeze(parts[0]), []).append(parts[1])
    src = sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/output/ohio_house_trades.csv"
    dest = sys.argv[2] if len(sys.argv) > 2 else f"{OUT}/stock_sic.csv"
    opener = gzip.open if src.endswith(".gz") else open
    trades = list(csv.DictReader(opener(src, "rt")))
    assets = sorted({r["asset"] for r in trades if r["asset_class"] == "Stock"})
    rows, missing = [], 0
    for a in assets:
        t = re.findall(r"\(([A-Za-z][A-Za-z.\-]{0,6})\)", a)
        t = t[-1].upper().replace(".", "-") if t else ""
        t = "" if t in ("NEW", "OLD") else t   # "(NEW)" marks a successor company, not a ticker
        hit, how = (None, "") if a.lower() in ALIASES else (by_ticker.get(t), "ticker")
        if not hit:
            hit, how = by_name.get(clean(ALIASES.get(a.lower(), a))), "name"
        sq = squeeze(a) if "CMN" in a or " " not in a.strip() else ""
        if not hit and len(sq) >= 5:
            hit, how = by_squeeze.get(sq), "name without spaces"
        if not hit:  # older or delisted companies: every name the SEC has on file
            key = clean(ALIASES.get(a.lower(), a))
            if not all_names.get(key) and len(sq) >= 5:
                key = "~" + sq
            best = None
            for cik in all_names.get(key, [])[:6]:
                p = get(f"https://data.sec.gov/submissions/CIK{cik}.json", f"{OUT}/submissions/CIK{cik}.json", ua)
                sub = json.load(open(p)) if p else {}
                n = len(sub.get("filings", {}).get("recent", {}).get("accessionNumber", []))
                if sub.get("sic") and (best is None or n > best[0]):
                    best = (n, cik, sub)
            if best and key:
                _, cik, sub = best
                rows.append({"asset": a, "ticker": t, "cik": cik, "sec_name": sub.get("name", ""), "sic": sub["sic"],
                             "sic_description": sub.get("sicDescription", ""), "matched_by": "historical name"})
                continue
        if not hit:
            missing += 1
            rows.append({"asset": a, "ticker": t, "cik": "", "sec_name": "", "sic": "", "sic_description": "", "matched_by": ""})
            continue
        cik = str(hit["cik_str"]).zfill(10)
        p = get(f"https://data.sec.gov/submissions/CIK{cik}.json", f"{OUT}/submissions/CIK{cik}.json", ua)
        sub = json.load(open(p)) if p else {}
        rows.append({"asset": a, "ticker": t or hit["ticker"], "cik": cik, "sec_name": hit["title"],
                     "sic": sub.get("sic", ""), "sic_description": sub.get("sicDescription", ""), "matched_by": how})
    with open(dest, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(len(assets), "stock assets;", len(assets) - missing, "matched;", missing, "without an SEC match")


if __name__ == "__main__":
    main()
