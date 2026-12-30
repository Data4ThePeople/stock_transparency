"""Download daily prices for each company in data/company/companies.csv and its benchmark (the
S&P 500 fund SPY) from Yahoo Finance's public chart service.

Writes data/company/prices/<TICKER>.csv with date, close (adjusted for splits, the price a reader
sees on a stock chart) and adj_close (also adjusted for dividends, used for daily returns).

Usage: python3 scripts/company/fetch_prices.py [TICKER ...]
"""
import csv, json, os, sys, time, urllib.error, urllib.request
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
    if not rows:
        raise urllib.error.HTTPError("", 404, "no prices", None, None)
    with open(f"{OUT}/{t}.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["date", "close", "adj_close"]); w.writerows(rows)
    print(t, len(rows), rows[0][0], rows[-1][0])


def main():
    """Every ticker in data/company/universe.csv, plus SPY. A file already downloaded is kept
    unless --refresh is given. Tickers Yahoo has no prices for are listed in
    data/company/prices/_missing.csv. --daily (the daily update) downloads every ticker again
    except those already on that list, which are tried once a week, on Sundays."""
    os.makedirs(OUT, exist_ok=True)
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    refresh = "--refresh" in sys.argv or "--daily" in sys.argv
    if "--daily" in sys.argv and datetime.now().weekday() != 6 and os.path.exists(f"{OUT}/_missing.csv"):
        skip = {r["ticker"] for r in csv.DictReader(open(f"{OUT}/_missing.csv"))}
    else:
        skip = set()
    uni = list(csv.DictReader(open(f"{ROOT}/data/company/universe.csv")))
    want = args or ["SPY"] + [u["yahoo"] for u in uni]
    if "--reverse" in sys.argv:   # a second copy can work from the end of the list
        want = want[::-1]
    missing = []
    for i, t in enumerate(want):
        if not refresh and not args and os.path.exists(f"{OUT}/{t}.csv"):
            continue
        if t in skip:
            continue
        for k in range(4):
            try:
                fetch(t); break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    missing.append(t); break
                time.sleep(10 * (k + 1))
            except Exception:
                time.sleep(10 * (k + 1))
        else:
            missing.append(t)
        time.sleep(0.4)
        if i % 200 == 0:
            print(i, "of", len(want), flush=True)
    if not args:
        have = {f[:-4] for f in os.listdir(OUT) if f.endswith(".csv") and not f.startswith("_")}
        with open(f"{OUT}/_missing.csv", "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["ticker"]); w.writerows([[t] for t in want if t not in have])
        print("no prices for", sum(1 for t in want if t not in have), "of", len(want))


if __name__ == "__main__":
    main()
