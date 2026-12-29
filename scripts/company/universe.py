"""List every stock and ETF members traded that the company view can show, with its ticker.

The hand-made list (data/company/companies.csv) comes first; its name patterns catch names the
automatic match misses. Every other trade gets a ticker from scripts/company/match.auto_ticker:
stocks through their SEC match (data/sectors/stock_sic_national.csv), ETFs and stock options
through a ticker in parentheses in the name. An option's ticker counts only if the stock itself
is on the list. Trades are counted with the member view's filter (in office, 2013 through the
latest filing).

Writes data/company/universe.csv: ticker, yahoo (the ticker as Yahoo Finance spells it), name,
kind (stock or etf), cik, trades, hand (1 for the hand-made list).

Usage: python3 scripts/company/universe.py
"""
import csv, gzip, json, os, re, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match

ROOT = match.ROOT


def main():
    cos, pats, ciks, sic = match.load()
    asof = max(f["filing_date"] for f in csv.DictReader(open(f"{ROOT}/output/national/filings.csv")))
    sec = {}
    for v in json.load(open(f"{ROOT}/data/sectors/company_tickers.json")).values():
        sec.setdefault(v["ticker"].upper().replace(".", "-"), (v["title"], str(v["cik_str"]).zfill(10)))
    n, names, kind, opt = Counter(), defaultdict(Counter), {}, Counter()
    with gzip.open(f"{ROOT}/output/national/trades.csv.gz", "rt") as fh:
        for t in csv.DictReader(fh):
            if t["in_office"] != "True" or not "2013-01-01" <= t["transaction_date"] <= asof:
                continue
            if match.company_of(t, pats, ciks, sic):
                continue
            tk = match.auto_ticker(t, sic).upper().replace(".", "-")
            if not tk:
                continue
            if t["asset_class"] == "Other":
                opt[tk] += 1
                continue
            n[tk] += 1
            names[tk][match.PAREN.sub("", t["asset"]).strip()] += 1
            kind[tk] = "etf" if t["asset_class"] == "Fund" else "stock"
    hand = {c["ticker"] for c in cos}
    rows = []
    for c in cos:
        rows.append({"ticker": c["ticker"], "yahoo": c["ticker"], "name": c["name"], "kind": c["kind"],
                     "cik": c["cik"], "trades": "", "hand": 1})
    for tk in sorted(n, key=lambda k: -n[k]):
        if tk in hand:
            continue
        title, cik = sec.get(tk, ("", ""))
        # The name filers used most, written in mixed case; the SEC's name if every filer used capitals
        mixed = [x for x, _ in names[tk].most_common() if re.search(r"[a-z]", x)]
        name = mixed[0] if mixed else (title.title() if title else names[tk].most_common(1)[0][0])
        name = re.sub(r"\s*-\s*Common Stock$|\s+Common Stock$", "", name)
        rows.append({"ticker": tk, "yahoo": tk, "name": name, "kind": kind[tk], "cik": cik if kind[tk] == "stock" else "",
                     "trades": n[tk] + opt[tk], "hand": 0})
    with open(f"{ROOT}/data/company/universe.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(len(rows), "tickers:", sum(r["kind"] == "stock" for r in rows), "stocks,", sum(r["kind"] == "etf" for r in rows), "ETFs;",
          sum(n.values()), "trades outside the hand list;", sum(opt[k] for k in opt if k in n), "options kept,",
          sum(opt[k] for k in opt if k not in n), "options with no stock on the list")


if __name__ == "__main__":
    main()
