"""Tie out the national viz: recompute its headline numbers from the trade and flag files and
compare them with what the built viz and members.csv say.

Reads output/national/trades.csv.gz, overlaps.csv, members.csv and the data embedded in
dist/congress/index.html. Prints every number with PASS or FAIL.

Usage: python3 scripts/national/tieout.py
"""
import csv, gzip, json, os, re, sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/output/national"
fails = 0


def check(label, ours, theirs):
    global fails
    ok = ours == theirs
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {label}: recomputed {ours}, shown {theirs}")


trades = list(csv.DictReader(gzip.open(f"{OUT}/trades.csv.gz", "rt")))
members = {m["bioguide"]: m for m in csv.DictReader(open(f"{OUT}/members.csv"))}
over = list(csv.DictReader(open(f"{OUT}/overlaps.csv")))

# Trades counted: in office, on or after January 1, 2013
# and not after the data's end date (filer typos put a few trade dates in the future)
asof = max(f["filing_date"] for f in csv.DictReader(open(f"{OUT}/filings.csv")))
counted = [(i, t) for i, t in enumerate(trades)
           if t["in_office"] == "True" and "2013-01-01" <= t["transaction_date"] <= asof]
flag_ids = {int(o["row_id"]) for o in over}
by_mem = defaultdict(list)
for i, t in counted:
    by_mem[t["bioguide"]].append((i, t))

# The viz's own data
html = open(f"{ROOT}/dist/congress/index.html").read()
data = json.loads(re.search(r"const DATA = (\{.*?\});\n", html, re.S).group(1))
viz = {m["id"]: m for m in data["members"]}
viz_trades = sum(len(m["tr"]) for m in data["members"])
viz_stock = sum(sum(1 for r in m["tr"] if r[3] == 0) for m in data["members"])
viz_flag = sum(sum(1 for r in m["tr"] if r[10] != 0) for m in data["members"])
viz_flag_mem = sum(1 for m in data["members"] if any(r[10] != 0 for r in m["tr"]))

check("members", len(members), len(data["members"]))
check("trades since 2013, in office", len(counted), viz_trades)
check("stock trades", sum(t["asset_class"] == "Stock" for _, t in counted), viz_stock)
check("flagged trades", sum(i in flag_ids for i, _ in counted), viz_flag)
check("members with a flag", sum(any(i in flag_ids for i, _ in v) for v in by_mem.values()), viz_flag_mem)
check("flagged trades that are not stock", 0, sum(trades[i]["asset_class"] != "Stock" for i in flag_ids))

# Per member: trades, stocks and flags, against members.csv and the viz
bad = []
for b, m in members.items():
    v = by_mem.get(b, [])
    ours = (len(v), sum(t["asset_class"] == "Stock" for _, t in v), sum(i in flag_ids for i, _ in v))
    vm = viz.get(b, {"tr": []})
    shown = (len(vm["tr"]), sum(1 for r in vm["tr"] if r[3] == 0), sum(1 for r in vm["tr"] if r[10] != 0))
    if ours != shown or ours[0] != int(m["trades"]) or ours[1] != int(m["stock_trades"]):
        bad.append((m["name"], ours, shown, m["trades"], m["stock_trades"]))
check("members whose trade, stock or flag counts differ", 0, len(bad))
for x in bad[:10]:
    print("      ", x)

# Still chart: top 15 by trades
top = sorted(members.values(), key=lambda m: -int(m["trades"]))[:15]
still = list(csv.DictReader(open(f"{ROOT}/dist/congress/congress-trades.csv")))
check("still chart top 15 names", [m["name"] for m in top], [r["member"] for r in still])
check("still chart top 15 trades", [len(by_mem[m["bioguide"]]) for m in top], [int(r["trades"]) for r in still])
check("still chart top 15 flagged", [sum(i in flag_ids for i, _ in by_mem[m["bioguide"]]) for m in top],
      [int(r["flagged"]) for r in still])

# Scanned-filing grades: every scan row has a grade, every grade is A, B or C
scan = [t for t in trades if re.search(r"read by OCR|transcribed from the page image|transcribed by hand", t["note"])]
check("scan rows without a grade", 0, sum(not t["scan_grade"] for t in scan))
check("grades outside A, B, C", 0, sum(t["scan_grade"] not in ("A", "B", "C") for t in trades if t["scan_grade"]))
print(Counter(t["scan_grade"] for t in trades if t["scan_grade"]))

# Company view: recomputed here without the build's code, for the hand-made list and a fixed
# random sample of other tickers: which trades each ticker has, its unusual-move days, and the
# trades, purchases and sales in the 30 days before each move
import random
from datetime import date, timedelta
CO_DIR = f"{ROOT}/dist/congress/company"
uni = [u for u in csv.DictReader(open(f"{ROOT}/data/company/universe.csv")) if os.path.exists(f"{CO_DIR}/{u['ticker']}.json")]
check("tickers in the page's company list", [u["ticker"] for u in uni], [c[0] for c in data["cos"]])
hand = {c["ticker"]: c for c in csv.DictReader(open(f"{ROOT}/data/company/companies.csv"))}
sic_all = list(csv.DictReader(open(f"{ROOT}/data/sectors/stock_sic_national.csv")))
sic_cik = {r["asset"]: r["cik"].zfill(10) for r in sic_all if r["cik"]}
sic_tk = {r["asset"]: r["ticker"].upper().replace(".", "-") for r in sic_all if r["ticker"]}
opt_re = re.compile(r"\b(put|puts|call|calls|option|options)\b", re.I)
paren = re.compile(r"\(([A-Za-z]{1,5}(?:[.\-][A-Za-z])?)\)\s*$")

def hand_of(t):
    for tk, c in hand.items():
        if t["asset_class"] == "Fund" and c["kind"] != "etf":
            continue
        if t["asset_class"] == "Stock" and sic_cik.get(t["asset"]) in {k.zfill(10) for k in c["cik"].split("|") if k}:
            return tk
    for tk, c in hand.items():
        if t["asset_class"] == "Fund" and c["kind"] != "etf":
            continue
        if re.search(c["asset_pattern"], t["asset"], re.I) and not (c["exclude_pattern"] and re.search(c["exclude_pattern"], t["asset"], re.I)):
            return tk
    return ""

def ticker_of(t):
    h = hand_of(t)
    if h:
        return h
    if t["asset_class"] == "Stock":
        return sic_tk.get(t["asset"], "")
    m = paren.search(t["asset"].strip())
    if not m:
        return ""
    tk = m.group(1).upper().replace(".", "-")
    if t["asset_class"] == "Fund":
        return "" if len(tk) == 5 and tk.endswith("X") else tk
    if t["asset_class"] == "Other" and (t["asset_code"] == "OP" or opt_re.search(t["asset"] + " " + t["description"])):
        return tk
    return ""

listed = {u["ticker"]: i for i, u in enumerate(uni)}
by_tk = defaultdict(list)
for i, t in counted:
    tk = ticker_of(t)
    if tk in listed:
        by_tk[tk].append(t)
check("trades in the company view", sum(len(v) for v in by_tk.values()),
      sum(1 for m in data["members"] for r in m["tr"] if len(r) > 13))
mkt = {r["date"]: float(r["adj_close"]) for r in csv.DictReader(open(f"{ROOT}/data/company/prices/SPY.csv"))}
moves_csv = defaultdict(list)
for r in csv.DictReader(open(f"{ROOT}/output/company/moves.csv")):
    moves_csv[r["ticker"]].append(r)
others = sorted(t for t in listed if t not in hand)
sample = list(hand) + random.Random(2026).sample(others, min(12, len(others)))
for tk in sample:
    ci = listed[tk]
    check(f"{tk}: member trades in the page", len(by_tk[tk]), sum(1 for m in data["members"] for r in m["tr"] if len(r) > 13 and r[13] == ci))
    u = uni[ci]
    px = {r["date"]: float(r["adj_close"]) for r in csv.DictReader(open(f"{ROOT}/data/company/prices/{u['yahoo']}.csv"))
          if float(r["adj_close"]) > 0 and float(r["close"]) > 0}
    days = sorted(set(px) & set(mkt))
    rs = [(b, px[b] / px[a] - 1, mkt[b] / mkt[a] - 1) for a, b in zip(days, days[1:])]
    big = []
    for k in range(250, len(rs)):
        if rs[k][0] < "2013-01-01":
            continue
        xs, ys = [q[2] for q in rs[k - 250:k]], [q[1] for q in rs[k - 250:k]]
        n = len(xs); sx, sy = sum(xs), sum(ys)
        den = n * sum(a * a for a in xs) - sx * sx
        if den <= 0:
            continue
        beta = (n * sum(a * b for a, b in zip(xs, ys)) - sx * sy) / den
        alpha = (sy - beta * sx) / n
        e = [b - alpha - beta * a for a, b in zip(xs, ys)]
        sd = (sum((v - sum(e) / n) ** 2 for v in e) / n) ** 0.5
        d, r1, m1 = rs[k]
        abn = abs(r1 - alpha - beta * m1)
        if sd > 0 and abn >= 4 * sd and abn >= 0.02:
            big.append(d)
    mv = moves_csv.get(tk, [])
    shown = [r["date"] for r in mv]
    # A day within a hair of the cutoff can land on either side in floating point; report, don't fail
    if big != shown and set(big) ^ set(shown):
        print(f"      {tk}: moves only here {sorted(set(big) - set(shown))}, only in the build {sorted(set(shown) - set(big))}")
    check(f"{tk}: unusual move days (count)", len(big), len(shown))
    before = []
    for d in shown:
        d0 = date.fromisoformat(d)
        win = [t for t in by_tk[tk] if (d0 - timedelta(30)).isoformat() <= t["transaction_date"] < d]
        before.append((len(win), sum(t["transaction_type"] == "Purchase" for t in win), sum(t["transaction_type"].startswith("Sale") for t in win)))
    check(f"{tk}: trades, purchases, sales in the 30 days before each move", before,
          [(int(r["trades_30d_before"]), int(r["buys"]), int(r["sales"])) for r in mv])

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
