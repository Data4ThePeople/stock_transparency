"""Download daily prices for each company in data/company/companies.csv and its benchmark (the
S&P 500 fund SPY) from Yahoo Finance's public chart service.

Writes data/company/prices/<TICKER>.csv with date, close (adjusted for splits, the price a reader
sees on a stock chart) and adj_close (also adjusted for dividends, used for daily returns).

Usage: python3 scripts/company/fetch_prices.py [TICKER ...]
"""
import csv, json, os, sys, time, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/data/company/prices"
URL = ("https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=1325376000&period2={end}"
       "&interval=1d&events=div%2Csplit")


def fetch(t):
    req = urllib.request.Request(URL.format(t=t, end=int(time.time()) + 86400), headers={"User-Agent": "Mozilla/5.0"})
    d = json.loads(urllib.request.urlopen(req, timeout=60).read())["chart"]["result"][0]
    q, adj = d["indicators"]["quote"][0]["close"], d["indicators"]["adjclose"][0]["adjclose"]
    rows = []
    for ts, c, a in zip(d["timestamp"], q, adj):
        if c is None or a is None:
            continue
        day = datetime.fromtimestamp(ts + d["meta"]["gmtoffset"], timezone.utc).date().isoformat()
        rows.append((day, round(c, 4), round(a, 6)))
    # Keep one row per date, and drop today: its price is not final until the market closes
    today = datetime.now(timezone.utc).date().isoformat()
    rows = [r for r in {r[0]: r for r in rows}.values() if r[0] < today]
    with open(f"{OUT}/{t}.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date", "close", "adj_close"]); w.writerows(rows)
    print(t, len(rows), rows[0][0], rows[-1][0])


def main():
    os.makedirs(OUT, exist_ok=True)
    cos = list(csv.DictReader(open(f"{ROOT}/data/company/companies.csv")))
    want = sys.argv[1:] or sorted({c["ticker"] for c in cos} | {c["benchmark"] for c in cos})
    for t in want:
        fetch(t); time.sleep(1)


if __name__ == "__main__":
    main()
