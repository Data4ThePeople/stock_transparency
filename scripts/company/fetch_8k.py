"""List each company's 8-K filings with the SEC (reports of events the company judges material) and
pull a short summary of each.

For the 100 largest companies (data/committees/company_list.csv) and any company marked "8k" in
data/company/companies.csv, reads its SEC filing index (data.sec.gov
submissions, cached in data/sectors/submissions/), keeps 8-K and 8-K/A filings from 2012 on, and
reads each filing's main document (cached in data/company/8k_cache/) for the first sentence of its
first reported item. Item 9.01 (exhibits) is not an event and is skipped.

Writes data/company/8k/<TICKER>.csv: date, form, items, label, snippet, url.

The SEC asks for a contact address in the User-Agent header; it comes from D4TP_CONTACT_EMAIL in
the central .env.

Usage: python3 scripts/company/fetch_8k.py [--refresh] [TICKER ...]
  --refresh  download each company's SEC filing index again (the daily run uses this), so new
             filings are found; filings already read stay cached.
"""
import csv, html, json, os, re, sys, time, urllib.request

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
from d4tp_env import load_env, get_key

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUB = f"{ROOT}/data/sectors/submissions"
CACHE = f"{ROOT}/data/company/8k_cache"
OUT = f"{ROOT}/data/company/8k"

# Plain-English names for 8-K items (from the SEC's Form 8-K instructions)
ITEMS = {
    "1.01": "Signed a major agreement", "1.02": "Ended a major agreement", "1.03": "Bankruptcy",
    "1.05": "Cybersecurity incident", "2.01": "Completed a purchase or sale of a business",
    "2.02": "Quarterly or yearly results", "2.03": "Took on new debt", "2.04": "Debt came due early",
    "2.05": "Job cuts or restructuring costs", "2.06": "Wrote down the value of assets",
    "3.01": "Stock exchange listing notice", "3.02": "Sold unregistered shares",
    "3.03": "Changed shareholder rights", "4.01": "Changed auditors", "4.02": "Past results can't be relied on",
    "5.01": "Change in control", "5.02": "Executive or board change", "5.03": "Changed bylaws or fiscal year",
    "5.05": "Changed ethics code", "5.07": "Shareholder vote results", "5.08": "Shareholder nomination dates",
    "7.01": "Information for investors", "8.01": "Other event",
}


# Official 8-K item titles, so a summary starts with what happened, not the heading
TITLES = ["Entry into a Material Definitive Agreement", "Termination of a Material Definitive Agreement",
          "Material Definitive Agreement", "Results of Operations and Financial Condition",
          "Operations and Financial Condition", "Completion of Acquisition or Disposition of Assets",
          "Acquisition or Disposition of Assets", "Creation of a Direct Financial Obligation or an Obligation under an Off-Balance Sheet Arrangement of a Registrant",
          "Departure of Directors or Certain Officers; Election of Directors; Appointment of Certain Officers; Compensatory Arrangements of Certain Officers",
          "Directors or Certain Officers; Election of Directors; Appointment of Certain Officers; Compensatory Arrangements of Certain Officers",
          "Amendments to Articles of Incorporation or Bylaws; Change in Fiscal Year", "Articles of Incorporation or Bylaws; Change in Fiscal Year",
          "Submission of Matters to a Vote of Security Holders", "Matters to a Vote of Security Holders",
          "Regulation FD Disclosure", "FD Disclosure", "Other Events", "Events", "Costs Associated with Exit or Disposal Activities",
          "Material Impairments", "Unregistered Sales of Equity Securities"]
TITLE_WORDS = "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in TITLES)


def get(url, ua):
    for i in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=60).read()
        except Exception:
            if i == 3:
                raise
            time.sleep(2 * (i + 1))


def filings(cik, ua):
    """Every filing in the company's SEC index, oldest pages included."""
    path = f"{SUB}/CIK{cik}.json"
    if not os.path.exists(path):
        open(path, "wb").write(get(f"https://data.sec.gov/submissions/CIK{cik}.json", ua)); time.sleep(0.2)
    d = json.load(open(path))
    parts = [d["filings"]["recent"]]
    for f in d["filings"].get("files", []):
        p = f"{SUB}/{f['name']}"
        if not os.path.exists(p):
            open(p, "wb").write(get(f"https://data.sec.gov/submissions/{f['name']}", ua)); time.sleep(0.2)
        parts.append(json.load(open(p)))
    for r in parts:
        for i, form in enumerate(r["form"]):
            yield {k: r[k][i] for k in ("form", "filingDate", "reportDate", "items", "accessionNumber", "primaryDocument")}


def text_of(raw):
    s = raw.decode("utf-8", "ignore")
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s)


def snippet(text, item):
    """The first sentence or two after the item's heading, up to about 240 characters."""
    m = None
    for m in re.finditer(r"Item\s*" + re.escape(item) + r"\.?\s*", text, re.I):
        pass  # the last match skips the table of contents and the cover page's checkbox list
    if not m:
        return ""
    body = text[m.end():m.end() + 1500]
    # Drop the item's official title, in whole or in part
    body = re.sub(r"^[\s.:\-]*(" + TITLE_WORDS + r")[\s,;.:\-]*", "", body, flags=re.I)
    body = re.sub(r"^(\([a-z]\)\s*)?(Retirement|Appointment|Resignation|Departure|Election)[^.]{0,80}?(?=\s(On|Effective|The|As)\s)", "", body).strip()
    body = re.split(r"\s+Item\s*\d\.\d\d", body)[0]
    body = re.sub(r"^\([a-z]\)\s*", "", body)
    out = ""
    for sent in re.split(r'(?<=[a-z0-9\)])\.\s+(?=[A-Z"\u201c])', body):
        out = (out + " " + sent.strip()).strip()
        if len(out) >= 120:
            break
    if len(out) < 25 or re.match(r"^(above|the information|see )", out, re.I):
        return ""
    out = out.rstrip(".") + "."
    return out if len(out) <= 260 else out[:257].rsplit(" ", 1)[0] + "..."


def companies():
    """The 100 largest companies, then any hand-listed company marked "8k", one row per ticker."""
    cos = {}
    for c in csv.DictReader(open(f"{ROOT}/data/committees/company_list.csv")):
        cos.setdefault(c["ticker"], {"ticker": c["ticker"], "cik": c["ciks"]})
    for c in csv.DictReader(open(f"{ROOT}/data/company/companies.csv")):
        if "8k" in c.get("extras", "") and c["ticker"] not in cos:
            cos[c["ticker"]] = {"ticker": c["ticker"], "cik": c["cik"]}
    return list(cos.values())


def main():
    load_env()
    ua = f"Data4ThePeople research {get_key('D4TP_CONTACT_EMAIL')}"
    os.makedirs(OUT, exist_ok=True)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    refresh = "--refresh" in sys.argv
    cos = [c for c in companies() if not args or c["ticker"] in args]
    for co in cos:
        if refresh:
            for cik in [c.zfill(10) for c in co["cik"].split("|") if c]:
                if os.path.exists(f"{SUB}/CIK{cik}.json"):
                    os.remove(f"{SUB}/CIK{cik}.json")
        # A company can file under more than one SEC number
        os.makedirs(f"{CACHE}/{co['ticker']}", exist_ok=True)
        rows, seen = [], set()
        for cik in [c.zfill(10) for c in co["cik"].split("|") if c]:
            for f in filings(cik, ua):
                if f["form"] not in ("8-K", "8-K/A") or f["filingDate"] < "2012-01-01" or f["accessionNumber"] in seen:
                    continue
                seen.add(f["accessionNumber"])
                items = [i for i in f["items"].split(",") if i and i != "9.01"]
                acc = f["accessionNumber"].replace("-", "")
                url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{f['primaryDocument']}"
                cp = f"{CACHE}/{co['ticker']}/{acc}.htm"
                if not os.path.exists(cp):
                    try:
                        raw = get(url, ua)
                    except Exception as e:   # an SEC outage on one filing: list it without a summary, retry next run
                        print("  could not read", url, e, flush=True); raw = b""
                    else:
                        open(cp, "wb").write(raw)
                    time.sleep(0.15)
                text = text_of(open(cp, "rb").read()) if os.path.exists(cp) else ""
                first = next((i for i in items if i not in ("2.02", "5.07")), items[0] if items else "")
                rows.append({"date": f["filingDate"], "form": f["form"], "items": "|".join(items),
                             "label": "; ".join(ITEMS.get(i, "Item " + i) for i in items) or "Exhibits only",
                             "snippet": snippet(text, first) if first else "", "url": url})
        rows.sort(key=lambda r: r["date"])
        with open(f"{OUT}/{co['ticker']}.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["date", "form", "items", "label", "snippet", "url"])
            w.writeheader(); w.writerows(rows)
        print(co["ticker"], len(rows), "8-K filings")


if __name__ == "__main__":
    main()
