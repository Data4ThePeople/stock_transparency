"""Build the data for the company view: one file per company in data/company/companies.csv.

For each company:
  - Daily closing prices from 2013 on (data/company/prices/, from scripts/company/fetch_prices.py).
  - Unusual moves: days the stock moved far more than the market would explain. Each day's return
    is compared with what the S&P 500 fund SPY did that day, using the stock's usual relation to the
    market over the previous 250 trading days (a market model: return = a + b x market return).
    The gap is the abnormal return. A day is an unusual move when the gap is at least 4 times the
    usual size of the gaps over those 250 days (their standard deviation).
  - For each unusual move, member trades in the company in the 30 days before it, compared with a
    typical 30 days: the trades in the year before that window, scaled to 30 days.
  - 8-K filings (data/company/8k/, from scripts/company/fetch_8k.py) and outside events, written
    by hand with a source for each (data/company/events/).

Member trades come from output/national/trades.csv.gz, with the same filter as the member view
(in office, dated 2013 through the latest filing), matched by scripts/company/match.py.

Writes dist/congress/company/<TICKER>.json (read by the page when a reader picks the company) and
output/company/<TICKER>_moves.csv (the unusual moves and trade counts, for the tie-out).

Usage: python3 scripts/company/build_company.py
"""
import csv, gzip, json, os, statistics as st, sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D0 = date(2013, 1, 1)
WINDOW, THRESHOLD, BEFORE, BASE = 250, 4.0, 30, 365


def prices(t):
    return [(r["date"], float(r["close"]), float(r["adj_close"])) for r in csv.DictReader(open(f"{ROOT}/data/company/prices/{t}.csv"))]


def unusual_moves(stock, mkt):
    """Every trading day from 2013 with its abnormal return and z-score; see the module docstring."""
    m = {d: a for d, _, a in mkt}
    days = [(d, a) for d, _, a in stock if d in m]
    r = [(d, a / pa - 1, m[d] / m[pd] - 1) for (pd, pa), (d, a) in zip(days, days[1:])]
    out = []
    for i in range(WINDOW, len(r)):
        win = r[i - WINDOW:i]
        x, y = [w[2] for w in win], [w[1] for w in win]
        mx, my = st.fmean(x), st.fmean(y)
        b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sum((a - mx) ** 2 for a in x)
        a = my - b * mx
        sd = st.pstdev([c - (a + b * xx) for xx, c in zip(x, y)])
        d, ri, mi = r[i]
        ab = ri - (a + b * mi)
        out.append({"date": d, "ret": ri, "mkt": mi, "beta": b, "abn": ab, "z": ab / sd})
    return [o for o in out if o["date"] >= D0.isoformat()]


def main():
    cos, pats, ciks, sic = match.load()
    asof = max(f["filing_date"] for f in csv.DictReader(open(f"{ROOT}/output/national/filings.csv")))
    names = {m["bioguide"]: m["name"] for m in csv.DictReader(open(f"{ROOT}/data/national/members.csv"))}
    trades = defaultdict(list)
    with gzip.open(f"{ROOT}/output/national/trades.csv.gz", "rt") as fh:
        for t in csv.DictReader(fh):
            td = t["transaction_date"]
            if t["in_office"] != "True" or td < "2013-01-01" or td > asof:
                continue
            tk = match.company_of(t, pats, ciks, sic)
            if tk:
                trades[tk].append(t)
    os.makedirs(f"{ROOT}/dist/congress/company", exist_ok=True)
    os.makedirs(f"{ROOT}/output/company", exist_ok=True)
    for co in cos:
        tk = co["ticker"]
        px = prices(tk)
        moves = unusual_moves(px, prices(co["benchmark"]))
        big = [o for o in moves if abs(o["z"]) >= THRESHOLD]
        tr = trades[tk]
        rows = []
        for o in big:
            d = date.fromisoformat(o["date"])
            w0, w1 = (d - timedelta(BEFORE)).isoformat(), (d - timedelta(1)).isoformat()
            b0 = (d - timedelta(BEFORE + BASE)).isoformat()
            win = [t for t in tr if w0 <= t["transaction_date"] <= w1]
            base = sum(1 for t in tr if b0 <= t["transaction_date"] < w0) * BEFORE / BASE
            buys = sum(1 for t in win if t["transaction_type"] == "Purchase")
            sells = sum(1 for t in win if t["transaction_type"].startswith("Sale"))
            rows.append({"date": o["date"], "return": round(o["ret"], 4), "market_return": round(o["mkt"], 4),
                         "abnormal_return": round(o["abn"], 4), "z": round(o["z"], 1), "trades_30d_before": len(win),
                         "buys": buys, "sales": sells, "members": len({t["bioguide"] for t in win}),
                         "typical_30d": round(base, 1),
                         "member_names": "; ".join(sorted({names.get(t["bioguide"], t["bioguide"]) for t in win}))})
        with open(f"{ROOT}/output/company/{tk}_moves.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        k8 = list(csv.DictReader(open(f"{ROOT}/data/company/8k/{tk}.csv")))
        ev = list(csv.DictReader(open(f"{ROOT}/data/company/events/{tk}.csv")))
        start = [p for p in px if p[0] >= D0.isoformat()]
        data = {
            "t": tk, "n": co["name"], "bench": co["benchmark"], "through": px[-1][0],
            "threshold": THRESHOLD, "window": WINDOW, "before": BEFORE,
            # Days since January 1, 2013, and the split-adjusted close
            "px": [[(date.fromisoformat(d) - D0).days, round(c, 4)] for d, c, _ in start],
            # Every trading day's abnormal return, so the readout can show it; z only where unusual
            "ab": [[(date.fromisoformat(o["date"]) - D0).days, round(o["abn"] * 100, 2), round(o["ret"] * 100, 2),
                    round(o["mkt"] * 100, 2)] + ([round(o["z"], 1)] if abs(o["z"]) >= THRESHOLD else []) for o in moves],
            "k8": [[r["date"], r["label"], r["snippet"], r["url"]] for r in k8 if r["date"] >= "2013-01-01"],
            "ev": [[r["date"], r["label"], r["description"], r["source_url"], r["confidence"]] for r in ev],
        }
        open(f"{ROOT}/dist/congress/company/{tk}.json", "w").write(json.dumps(data, separators=(",", ":"), ensure_ascii=False))
        print(tk, len(start), "days;", len(big), "unusual moves;", len(tr), "member trades;", len(data["k8"]), "8-Ks;",
              len(ev), "events")


if __name__ == "__main__":
    main()
