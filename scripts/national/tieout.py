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

print("FAILURES:", fails)
sys.exit(1 if fails else 0)
