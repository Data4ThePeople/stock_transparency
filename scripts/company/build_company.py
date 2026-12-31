"""Build the data for the company view: one small file per stock or ETF members traded.

The list of tickers is data/company/universe.csv (scripts/company/universe.py); a ticker is shown
when Yahoo Finance has its prices (data/company/prices/, scripts/company/fetch_prices.py).

For each ticker:
  - Daily closing prices from 2013 on.
  - Unusual moves: days the stock moved far more than the market would explain. Each day's return
    is compared with what the S&P 500 fund SPY did that day, using the stock's usual relation to the
    market over the previous 250 trading days (a market model: return = a + b x market return).
    The gap is the abnormal return. A day is an unusual move when the gap is at least 4 times the
    usual size of the gaps over those 250 days (their standard deviation).
  - 8-K filings (data/company/8k/) for the 100 largest companies; for the hand-made list's
    companies marked with extras in data/company/companies.csv, outside events written by hand with a source for each
    (data/company/events/).

Member trades in each ticker (in office, dated 2013 through the latest filing) are counted before
each unusual move: in the 30 days before it, and in a typical 30 days (the trades in the year
before that window, scaled to 30 days).

A ticker is shown only with at least 60 days of prices and at least one member trade inside them;
the others are listed in output/company/skipped.csv.

Writes dist/congress/company/_market.json (the S&P 500 fund's trading days and closes, shared by
every ticker), dist/congress/company/<TICKER>.json (read by the page when a reader picks the
ticker) and output/company/moves.csv (every unusual move with its trade counts, for the tie-out).

Prices are stored compactly: each close is a whole number (the price times a scale), written as
the change from the day before, on the market's trading days from the ticker's first day.

Usage: python3 scripts/company/build_company.py [TICKER ...]   (no tickers: every ticker with prices)
"""
import csv, gzip, json, math, os, sys
from collections import defaultdict
from datetime import date, timedelta

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match

ROOT = match.ROOT
D0 = date(2013, 1, 1)
WINDOW, THRESHOLD, BEFORE, BASE = 250, 4.0, 30, 365
# A move must also be at least 2% beyond the market: funds that track the S&P 500 follow SPY so
# closely that a gap of a fraction of a percent can pass the 4-times test
FLOOR = 0.02


def is_move(o):
    return abs(o["z"]) >= THRESHOLD and abs(o["abn"]) >= FLOOR
PX = f"{ROOT}/data/company/prices"
DIST = f"{ROOT}/dist/congress/company"


def prices(t):
    path = f"{PX}/{t}.csv"
    if not os.path.exists(path):
        return []
    return [(r["date"], float(r["close"]), float(r["adj_close"])) for r in csv.DictReader(open(path))
            if float(r["close"]) > 0 and float(r["adj_close"]) > 0]


def unusual_moves(stock, mkt):
    """Every trading day from 2013 with its abnormal return and z-score (see the module docstring).
    Rolling sums give the 250-day fit for every day at once; the result is the same as fitting
    each window on its own."""
    m = {d: a for d, _, a in mkt}
    days = [(d, a) for d, _, a in stock if d in m]
    if len(days) < WINDOW + 2:
        return []
    a = np.array([x for _, x in days]); b = np.array([m[d] for d, _ in days])
    y, x = a[1:] / a[:-1] - 1, b[1:] / b[:-1] - 1
    dates = [d for d, _ in days[1:]]
    c = lambda v: np.concatenate([[0.0], np.cumsum(v)])
    Sx, Sy, Sxx, Sxy, Syy = c(x), c(y), c(x * x), c(x * y), c(y * y)
    out = []
    n = WINDOW
    for i in range(WINDOW, len(y)):
        sx, sy = Sx[i] - Sx[i - n], Sy[i] - Sy[i - n]
        sxx, sxy, syy = Sxx[i] - Sxx[i - n], Sxy[i] - Sxy[i - n], Syy[i] - Syy[i - n]
        vx = n * sxx - sx * sx
        if vx <= 0 or dates[i] < D0.isoformat():
            continue
        beta = (n * sxy - sx * sy) / vx
        alpha = (sy - beta * sx) / n
        var = (syy - 2 * alpha * sy - 2 * beta * sxy + n * alpha * alpha + 2 * alpha * beta * sx + beta * beta * sxx) / n
        if var <= 0:
            continue
        ab = y[i] - (alpha + beta * x[i])
        out.append({"date": dates[i], "ret": float(y[i]), "mkt": float(x[i]), "abn": float(ab), "z": float(ab / math.sqrt(var))})
    return out


def pack(closes):
    """Closes (None on a day with no price) as whole numbers at a scale that keeps five
    significant digits for the lowest price, each written as the change from the last price."""
    vals = [v for v in closes if v is not None]
    scale = 10 ** max(0, 4 - math.floor(math.log10(min(vals))))
    out, last = [], 0
    for v in closes:
        if v is None:
            out.append(None)
        else:
            q = round(v * scale); out.append(q - last); last = q
    return scale, out


def main():
    cos, pats, ciks, sic = match.load()
    extras = {c["ticker"]: c.get("extras", "") for c in cos}
    only = set(sys.argv[1:])   # build just these tickers, e.g. while the rest are still downloading
    uni = [u for u in csv.DictReader(open(f"{ROOT}/data/company/universe.csv"))
           if os.path.exists(f"{PX}/{u['yahoo']}.csv") and (not only or u["ticker"] in only)]
    known = {u["ticker"] for u in uni}
    asof = max(f["filing_date"] for f in csv.DictReader(open(f"{ROOT}/output/national/filings.csv")))
    names = {m["bioguide"]: m["name"] for m in csv.DictReader(open(f"{ROOT}/data/national/members.csv"))}
    trades = defaultdict(list)
    with gzip.open(f"{ROOT}/output/national/trades.csv.gz", "rt") as fh:
        for t in csv.DictReader(fh):
            td = t["transaction_date"]
            if t["in_office"] != "True" or td < "2013-01-01" or td > asof:
                continue
            tk = match.company_of(t, pats, ciks, sic) or match.auto_ticker(t, sic).upper().replace(".", "-")
            if tk in known:
                trades[tk].append(t)
    os.makedirs(DIST, exist_ok=True); os.makedirs(f"{ROOT}/output/company", exist_ok=True)
    spy = prices("SPY")
    cal = [d for d, _, _ in spy if d >= D0.isoformat()]
    pos = {d: i for i, d in enumerate(cal)}
    sc, q = pack([c for d, c, _ in spy if d >= D0.isoformat()])
    json.dump({"days": [(date.fromisoformat(d) - D0).days for d in cal], "scale": sc, "q": q, "through": cal[-1]},
              open(f"{DIST}/_market.json", "w"), separators=(",", ":"))
    allrows, early, skipped = [], 0, []
    for u in uni:
        tk = u["ticker"]
        px = [p for p in prices(u["yahoo"]) if p[0] in pos]
        tr = trades[tk]
        # Shown only with at least 60 days of prices and a member trade inside them; a short or
        # late price history can mean Yahoo has a different security under the ticker now
        if len(px) < 60 or not any(px[0][0] <= t["transaction_date"] <= px[-1][0] for t in tr):
            skipped.append(tk)
            continue
        moves = unusual_moves(prices(u["yahoo"]), spy)
        early += sum(1 for t in tr if t["transaction_date"] < px[0][0])
        for o in moves:
            if not is_move(o):
                continue
            d = date.fromisoformat(o["date"])
            w0, b0 = (d - timedelta(BEFORE)).isoformat(), (d - timedelta(BEFORE + BASE)).isoformat()
            win = [t for t in tr if w0 <= t["transaction_date"] < o["date"]]
            allrows.append({"ticker": tk, "date": o["date"], "return": round(o["ret"], 4), "market_return": round(o["mkt"], 4),
                            "abnormal_return": round(o["abn"], 4), "z": round(o["z"], 1), "trades_30d_before": len(win),
                            "buys": sum(t["transaction_type"] == "Purchase" for t in win),
                            "sales": sum(t["transaction_type"].startswith("Sale") for t in win),
                            "members": len({t["bioguide"] for t in win}),
                            "typical_30d": round(sum(1 for t in tr if b0 <= t["transaction_date"] < w0) * BEFORE / BASE, 1),
                            "member_names": "; ".join(sorted({names.get(t["bioguide"], t["bioguide"]) for t in win}))})
        first = pos[px[0][0]]
        by = {d: c for d, c, _ in px}
        scale, qq = pack([by.get(d) for d in cal[first:]])
        data = {"t": tk, "n": u["name"], "k": u["kind"], "through": px[-1][0], "threshold": THRESHOLD, "floor": round(FLOOR * 100), "before": BEFORE,
                "s": first, "scale": scale, "q": qq,
                # Unusual moves only: market day index, abnormal return, return, market return, z (percent)
                "ab": [[pos[o["date"]], round(o["abn"] * 100, 2), round(o["ret"] * 100, 2), round(o["mkt"] * 100, 2), round(o["z"], 1)]
                       for o in moves if is_move(o) and o["date"] in pos]}
        ex = extras.get(tk, "")
        k8 = f"{ROOT}/data/company/8k/{tk}.csv"   # the 100 largest companies and any marked "8k" (scripts/company/fetch_8k.py)
        if os.path.exists(k8):
            # The fifth field marks an earnings release (item 2.02), which the page draws as its own layer
            data["k8"] = [[r["date"], r["label"], r["snippet"], r["url"], int("2.02" in r["items"].split("|"))]
                          for r in csv.DictReader(open(k8)) if r["date"] >= "2013-01-01" and r["items"]]   # exhibits only: no event
        if "events" in ex:
            data["ev"] = [[r["date"], r["label"], r["description"], r["source_url"], r["confidence"]] for r in csv.DictReader(open(f"{ROOT}/data/company/events/{tk}.csv"))]
        open(f"{DIST}/{tk}.json", "w").write(json.dumps(data, separators=(",", ":"), ensure_ascii=False))
    shown = {u["ticker"] for u in uni} - set(skipped)
    for f in os.listdir(DIST):   # files of tickers no longer shown
        if f.endswith(".json") and not f.startswith("_") and f[:-5] not in shown:
            os.remove(f"{DIST}/{f}")
    with open(f"{ROOT}/output/company/skipped.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["ticker", "member_trades"]); w.writerows([[t, len(trades[t])] for t in skipped])
    with open(f"{ROOT}/output/company/moves.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(allrows[0])); w.writeheader(); w.writerows(allrows)
    size = sum(os.path.getsize(f"{DIST}/{f}") for f in os.listdir(DIST))
    print(len(shown), "tickers shown;", len(skipped), "with prices too short or after every trade;", len(allrows), "unusual moves;", sum(len(v) for v in trades.values()),
          "trades;", early, "trades dated before the ticker's first price;", round(size / 1e6, 1), "MB of files")


if __name__ == "__main__":
    main()
