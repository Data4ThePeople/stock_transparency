"""Which stocks and ETFs had the most member trading in the 30 days before their unusual moves.

Counting rules, so one busy day or one cluster of moves does not dominate:
- A "trading day" is one member, one date, one direction (buy or sell). Ten lots a member
  reports on one day in one direction count once.
- Each trading day counts once per ticker, even when it falls before several moves.
- "Before a move" means 1 to 30 calendar days before an unusual-move day (build_company.py).
- Expected = the ticker's trading days x the share of its days that fall before a move. The
  share comes from the days the ticker could have an unusual move: from a year after its first
  price (the model needs 250 trading days) to its last price.
- "Matching direction": a purchase before a rise beyond the market, or a sale before a fall,
  judged against the first move after the trade.
- p: the chance of at least that many trading days before moves if trading days fell on random
  dates (binomial). Many tickers are tested, so a small p alone means little.

None of this says any trade was made on inside information.

Writes output/company/before_moves_by_ticker.csv and output/company/before_moves_top.csv.
Usage: python3 scripts/company/before_moves.py
"""
import csv
import gzip
import math
import os
import sys
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/output/company"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match  # noqa: E402

def binom_sf(k, n, p):
    """P(X >= k) for X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    lp, lq = math.log(p), math.log1p(-p)
    tot = 0.0
    for i in range(k, n + 1):
        tot += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
    return min(1.0, tot)

def main():
    cos, pats, ciks, sic = match.load()
    uni = {u["ticker"]: u for u in csv.DictReader(open(f"{ROOT}/data/company/universe.csv"))}
    shown = {f[:-5] for f in os.listdir(f"{ROOT}/dist/congress/company") if f.endswith(".json") and not f.startswith("_")}
    asof = max(f["filing_date"] for f in csv.DictReader(open(f"{ROOT}/output/national/filings.csv")))
    names = {m["bioguide"]: m["name"] for m in csv.DictReader(open(f"{ROOT}/data/national/members.csv"))}
    moves = defaultdict(list)
    for r in csv.DictReader(open(f"{OUT}/moves.csv")):
        moves[r["ticker"]].append((r["date"], float(r["abnormal_return"])))
    days = defaultdict(set)   # ticker -> {(member, date, +1 buy / -1 sell)}
    with gzip.open(f"{ROOT}/output/national/trades.csv.gz", "rt") as fh:
        for t in csv.DictReader(fh):
            td = t["transaction_date"]
            if t["in_office"] != "True" or td < "2013-01-01" or td > asof:
                continue
            tk = match.company_of(t, pats, ciks, sic) or match.auto_ticker(t, sic).upper().replace(".", "-")
            if tk not in shown:
                continue
            ty = t["transaction_type"]
            d = 1 if ty == "Purchase" else -1 if ty.startswith("Sale") else 0
            if d:
                days[tk].add((t["bioguide"], td, d))
    rows, top = [], []
    for tk in shown:
        px = [r["date"] for r in csv.DictReader(open(f"{ROOT}/data/company/prices/{uni[tk]['yahoo']}.csv"))]
        start = max(date(2014, 1, 1), date.fromisoformat(px[0]) + timedelta(365))
        end = date.fromisoformat(px[-1])
        span = (end - start).days + 1
        if span < 365:
            continue
        mv = sorted((date.fromisoformat(d), a) for d, a in moves.get(tk, []) if date.fromisoformat(d) >= start)
        before = set()
        for d, _ in mv:
            for k in range(1, 31):
                x = d - timedelta(k)
                if x >= start:
                    before.add(x)
        share = len(before) / span
        mdates = [d for d, _ in mv]
        n = hit = match_ = against = 0
        mem = set()
        for (b, td, dr) in days[tk]:
            x = date.fromisoformat(td)
            if not start <= x <= end:
                continue
            n += 1
            if x in before:
                hit += 1
                mem.add(b)
                d, a = mv[bisect_right(mdates, x)]   # the first move after the trade
                if (a > 0) == (dr > 0):
                    match_ += 1
                else:
                    against += 1
        exp = n * share
        rows.append(dict(ticker=tk, name=uni[tk]["name"], kind=uni[tk]["kind"], unusual_moves=len(mv),
                         share_of_days_before_a_move=round(share * 100, 1), trading_days=n,
                         trading_days_before_moves=hit, expected=round(exp, 1), extra=round(hit - exp, 1),
                         pct_above_expected=round((hit / exp - 1) * 100) if exp else "",
                         matching_direction=match_, against_direction=against,
                         matching_pct=round(match_ / hit * 100) if hit else "",
                         members_before_moves=len(mem), p=f"{binom_sf(hit, n, share):.2g}",
                         member_names="; ".join(sorted(names.get(b, b) for b in mem))))
        # Single moves: distinct members and trading days in the 30 days before each
        for d, a in mv:
            w = [(b, td, dr) for (b, td, dr) in days[tk] if d - timedelta(30) <= date.fromisoformat(td) < d]
            if w:
                top.append(dict(ticker=tk, name=uni[tk]["name"], date=d.isoformat(),
                                move_beyond_market_pct=round(a * 100, 1), trading_days=len(w),
                                members=len({x[0] for x in w}),
                                matching_direction=sum((dr > 0) == (a > 0) for _, _, dr in w),
                                member_names="; ".join(sorted({names.get(x[0], x[0]) for x in w}))))
    rows.sort(key=lambda r: -r["extra"])
    with open(f"{OUT}/before_moves_by_ticker.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    top.sort(key=lambda r: (-r["members"], -r["trading_days"]))
    with open(f"{OUT}/before_moves_top.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(top[0])); w.writeheader(); w.writerows(top[:500])
    n = sum(r["trading_days"] for r in rows); h = sum(r["trading_days_before_moves"] for r in rows)
    e = sum(r["expected"] for r in rows); m = sum(r["matching_direction"] for r in rows)
    print(f"{len(rows)} tickers; {n} member trading days; {h} fell in the 30 days before a move, "
          f"{e:.0f} expected ({(h / e - 1) * 100:+.0f}%); {m} of {h} ({m / h * 100:.0f}%) matched the move's direction")

if __name__ == "__main__":
    main()
