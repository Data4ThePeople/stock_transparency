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

# Company view: trades matched to each company, unusual moves and trades before them, recomputed
# here without the build's code
from datetime import date, timedelta
sic_cik = {r["asset"]: r["cik"].zfill(10) for r in csv.DictReader(open(f"{ROOT}/data/sectors/stock_sic_national.csv")) if r["cik"]}
for ci, co in enumerate(csv.DictReader(open(f"{ROOT}/data/company/companies.csv"))):
    tk, pat = co["ticker"], re.compile(co["asset_pattern"], re.I)
    mine = [(i, t) for i, t in counted if t["asset_class"] != "Fund" and (
        (t["asset_class"] == "Stock" and sic_cik.get(t["asset"]) == co["cik"].zfill(10)) or pat.search(t["asset"]))]
    shown = sum(1 for m in data["members"] for r in m["tr"] if len(r) > 13 and r[13] == ci)
    check(f"{tk}: member trades in the company view", len(mine), shown)
    check(f"{tk}: members who traded", len({t["bioguide"] for _, t in mine}),
          sum(1 for m in data["members"] if any(len(r) > 13 and r[13] == ci for r in m["tr"])))
    cj = json.load(open(f"{ROOT}/dist/congress/company/{tk}.json"))
    px = {r["date"]: float(r["adj_close"]) for r in csv.DictReader(open(f"{ROOT}/data/company/prices/{tk}.csv"))}
    mk = {r["date"]: float(r["adj_close"]) for r in csv.DictReader(open(f"{ROOT}/data/company/prices/{co['benchmark']}.csv"))}
    days = sorted(set(px) & set(mk))
    check(f"{tk}: price days from 2013", sum(d >= "2013-01-01" for d in days), len(cj["px"]))
    rs = [(b, px[b] / px[a] - 1, mk[b] / mk[a] - 1) for a, b in zip(days, days[1:])]
    big = []
    for k in range(250, len(rs)):
        xs, ys = [q[2] for q in rs[k - 250:k]], [q[1] for q in rs[k - 250:k]]
        n = len(xs); sx, sy = sum(xs), sum(ys)
        beta = (n * sum(a * b for a, b in zip(xs, ys)) - sx * sy) / (n * sum(a * a for a in xs) - sx * sx)
        alpha = (sy - beta * sx) / n
        e = [b - alpha - beta * a for a, b in zip(xs, ys)]
        sd = (sum((v - sum(e) / n) ** 2 for v in e) / n) ** 0.5
        d, r1, m1 = rs[k]
        if d >= "2013-01-01" and abs(r1 - alpha - beta * m1) >= 4 * sd:
            big.append(d)
    mv = list(csv.DictReader(open(f"{ROOT}/output/company/{tk}_moves.csv")))
    check(f"{tk}: unusual move days", big, [r["date"] for r in mv])
    check(f"{tk}: unusual moves in the page", len(big), sum(1 for a in cj["ab"] if len(a) > 4))
    before = []
    for d in big:
        d0 = date.fromisoformat(d)
        win = [t for _, t in mine if (d0 - timedelta(30)).isoformat() <= t["transaction_date"] < d]
        before.append((len(win), sum(t["transaction_type"] == "Purchase" for t in win), sum(t["transaction_type"].startswith("Sale") for t in win)))
    check(f"{tk}: trades, purchases, sales in the 30 days before each move", before,
          [(int(r["trades_30d_before"]), int(r["buys"]), int(r["sales"])) for r in mv])
    k8 = sum(1 for r in csv.DictReader(open(f"{ROOT}/data/company/8k/{tk}.csv")) if r["date"] >= "2013-01-01")
    check(f"{tk}: 8-K filings from 2013", k8, len(cj["k8"]))

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
