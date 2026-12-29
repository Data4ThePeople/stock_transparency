"""Build dist/congress/index.html: every member of the 119th Congress, their disclosed trades since
2013, their committee seats and trades in industries their committees oversaw at the time.

Inputs: output/national/trades.csv.gz, members.csv, overlaps.csv, trade_sectors.csv.gz,
data/national/members.csv, data/national/assignments.csv.
Template: scripts/viz/congress.html. Theme: scripts/viz/d4tp_chart.css.

The data is stored in the page in a compact form: each trade is a short list of numbers that
point into shared lists of asset names, industries, filings and committee seats.

The company view's data (prices, unusual moves, 8-Ks, events) is in dist/congress/company/, built
by scripts/company/build_company.py (run it first) and loaded when a reader picks a company; the
market file and the first company's file are also put in the page.

Usage: python3 scripts/national/build_viz.py
"""
import csv, gzip, json, os, re, sys
from collections import defaultdict
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from flag_overlaps import congress
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "company"))
import match

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/output/national"
D0 = date(2013, 1, 1)
TYPE = {"Purchase": 0, "Sale": 1, "Sale (partial)": 2, "Exchange": 3}
CLASS = {"Stock": 0, "Fund": 1, "Bond": 2, "Real estate": 3, "Other": 4}
OWN = {"": 0, "SP": 1, "JT": 2, "DC": 3}
LEAD = re.compile(r"chair|ranking", re.I)


def short_committee(name):
    n = re.sub(r"^(House|Senate|United States Senate) ", "", name)
    n = re.sub(r"^(Permanent |Special )?Select (Committee|Subcommittee) on (the )?", "Select: ", n)
    n = re.sub(r"^(Special )?Committee on (the )?", "", n)
    n = n.replace("Select: Intelligence", "Intelligence").replace("Caucus on ", "")
    n = re.sub(r"^Education and (the )?(Workforce|Labor)$", "Education and Workforce", n)
    n = re.sub(r"^Oversight and (Government Reform|Reform|Accountability)$", "Oversight", n)
    return n


def led(title):
    return bool(LEAD.search(title or "")) and "vice" not in (title or "").lower()


class Pool:
    """A shared list of values; each value is stored once and referred to by its position."""
    def __init__(self, first=None):
        self.items, self.idx = [], {}
        if first is not None:
            self.add(first)

    def add(self, v):
        k = json.dumps(v)
        if k not in self.idx:
            self.idx[k] = len(self.items); self.items.append(v)
        return self.idx[k]


def doc_ref(url, ftype, filed):
    m = re.search(r"/public_disc/(ptr-pdfs|financial-pdfs)/(\d{4})/(\w+)\.pdf", url)
    if m:
        return ["H" + ("P" if m.group(1) == "ptr-pdfs" else "F"), m.group(2), m.group(3), ftype, filed]
    m = re.search(r"/search/view/([\w-]+)/(?:regular/)?([0-9a-f-]+)/", url)
    if m:
        return ["S", m.group(1), m.group(2), ftype, filed]
    return ["U", url, "", ftype, filed]


def main():
    mem = {m["bioguide"]: m for m in csv.DictReader(open(f"{ROOT}/data/national/members.csv"))}
    summ = {m["bioguide"]: m for m in csv.DictReader(open(f"{OUT}/members.csv"))}
    with gzip.open(f"{OUT}/trade_sectors.csv.gz", "rt") as fh:
        sect = {int(r["row_id"]): r for r in csv.DictReader(fh)}
    flags = defaultdict(list)
    for o in csv.DictReader(open(f"{OUT}/overlaps.csv")):
        flags[int(o["row_id"])].append(o)

    seats = defaultdict(lambda: defaultdict(dict))  # bioguide -> (chamber, committee) -> congress -> {sub: title}
    for r in csv.DictReader(open(f"{ROOT}/data/national/assignments.csv")):
        d = seats[r["bioguide"]][(r["chamber"], r["committee"])].setdefault(congress(r["snapshot"]), {})
        d[r["subcommittee"]] = d.get(r["subcommittee"]) or r["title"]

    asof = max(f["filing_date"] for f in csv.DictReader(open(f"{OUT}/filings.csv")))
    assets, secs, bases, amts = Pool(), Pool(""), Pool(""), Pool()
    docs, whys, wlists = Pool(), Pool(), Pool([])
    # Company view: a trade in a company with its own page carries the company's position in
    # DATA.cos and its option kind (0 shares, 1 call, 2 put, 3 option of unknown kind)
    # The company view lists every ticker with prices (scripts/company/build_company.py wrote a file for each)
    cos, pats, ciks, sic = match.load()
    uni = [u for u in csv.DictReader(open(f"{ROOT}/data/company/universe.csv"))
           if os.path.exists(f"{ROOT}/dist/congress/company/{u['ticker']}.json")]
    co_idx = {u["ticker"]: i for i, u in enumerate(uni)}
    co_n = defaultdict(int)
    OPT = {"": 0, "call": 1, "put": 2, "option": 3}
    trades = defaultdict(list)
    with gzip.open(f"{OUT}/trades.csv.gz", "rt") as fh:
        for i, t in enumerate(csv.DictReader(fh)):
            td = t["transaction_date"]
            if t["in_office"] != "True" or td < "2013-01-01" or td > asof:
                continue
            fl = flags.get(i, [])
            full = {o["committee"] for o in fl if not o["subcommittee"]}
            fl = [o for o in fl if not (o["subcommittee"] and o["committee"] in full and not led(o["title"]))]
            wl, seen = [], set()
            two = len({ch for ch, _ in seats[t["bioguide"]]}) > 1
            for o in fl:
                k = (o["committee"], o["subcommittee"])
                if k in seen:
                    continue
                seen.add(k)
                name = short_committee(o["committee"])
                if two:
                    name += " (Senate)" if o["committee"].startswith("Senate") else " (House)"
                wl.append(whys.add([name, o["subcommittee"], o["title"], o["why"], o["sources"].split("|")]))
            s = sect.get(i, {})
            late = int(t["days_to_ptr"]) if t["days_to_ptr"] and int(t["days_to_ptr"]) > 45 else 0
            trades[t["bioguide"]].append([
                (date.fromisoformat(td) - D0).days, TYPE.get(t["transaction_type"], 3), assets.add(t["asset"]),
                CLASS.get(t["asset_class"], 4), amts.add(t["amount_range"]), secs.add(s.get("sector", "")),
                bases.add(s.get("sector_basis", "") if s.get("sector") else ""), OWN.get(t["owner"], 0),
                docs.add(doc_ref(t["source_url"], t["filing_type"], t["filing_date"])), late,
                wlists.add(sorted(wl)), 1 if t["on_ptr"] == "True" else 0, t.get("scan_grade", "")])
            tk = match.company_of(t, pats, ciks, sic) or match.auto_ticker(t, sic).upper().replace(".", "-")
            if tk in co_idx:
                trades[t["bioguide"]][-1] += [co_idx[tk], OPT[match.option_kind(t)]]
                co_n[tk] += 1

    members = []
    for b, m in mem.items():
        s = summ[b]
        two = len({ch for ch, _ in seats[b]}) > 1
        com = []
        for (ch, cname), by_c in sorted(seats[b].items(), key=lambda kv: (min(kv[1]), kv[0][1])):
            if min(by_c) < congress("2013-01-03"):
                by_c = {c: v for c, v in by_c.items() if c >= congress("2013-01-03")}
            if not by_c:
                continue
            label = short_committee(cname) + ((" (Senate)" if ch == "senate" else " (House)") if two else "")
            com.append([label, 0, [[c, by_c[c].get("", "")] for c in sorted(by_c)]])
            subs = defaultdict(dict)
            for c, d in by_c.items():
                for sub, title in d.items():
                    if sub:
                        subs[sub][c] = title
            for sub, by_sc in sorted(subs.items(), key=lambda kv: min(kv[1])):
                if "Appropriations" in cname or any(led(t) for t in by_sc.values()):
                    com.append([sub, 1, [[c, by_sc[c]] for c in sorted(by_sc)]])
        spans = json.loads(m["spans"])
        members.append({
            "id": b, "n": m["name"], "sworn": m["sworn"], "st": m["state"], "ch": "S" if m["chamber"] == "Senate" else "H",
            "d": m["district"], "p": m["party"], "cur": m["current"] == "True", "left": m["left_office"],
            "spans": [[max(a, "2013-01-01"), e] for a, e in spans if e > "2013-01-01"],
            "s": {k: s[k] for k in ("trades", "stock_trades", "fund_trades", "ptr_filings", "stock_trades_annual_only",
                                     "ptr_trades_over_45_days", "years_counted", "scanned_filings_ocr", "scanned_rows_skipped", "scanned_filings_unread")},
            "com": com, "tr": sorted(trades[b])})
    data = {"asof": asof, "assets": assets.items, "secs": secs.items, "bases": bases.items, "amts": amts.items,
            "docs": docs.items, "whys": whys.items, "wl": wlists.items, "members": members,
            # Ticker, name, kind (stock or etf) and member trades, for the company search
            "cos": [[u["ticker"], u["name"], u["kind"], co_n[u["ticker"]]] for u in uni],
            # The market file and the first company's file are put in the page, so the company view opens at once
            "coPre": {k: json.load(open(f"{ROOT}/dist/congress/company/{k}.json")) for k in ("_market", uni[0]["ticker"])} if uni else {}}
    tpl = open(f"{ROOT}/scripts/viz/congress.html").read()
    css = open(f"{ROOT}/scripts/viz/d4tp_chart.css").read()
    js = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    html = tpl.replace("/*__D4CSS__*/", css).replace("/*__DATA__*/", "const DATA = " + js + ";")
    os.makedirs(f"{ROOT}/dist/congress", exist_ok=True)
    open(f"{ROOT}/dist/congress/index.html", "w").write(html)
    print("dist/congress/index.html", round(len(html.encode()) / 1024), "KB;",
          sum(len(m["tr"]) for m in members), "trades;", len(assets.items), "assets;", len(docs.items), "filings")


if __name__ == "__main__":
    main()
