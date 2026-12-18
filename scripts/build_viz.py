"""Build dist/index.html: an interactive viz of each Ohio House member's disclosed trades,
committee seats and flagged overlaps.

Inputs: output/ohio_house_trades.csv, output/ohio_house_summary.csv,
output/ohio_house_overlaps.csv, output/ohio_house_trades_sectors.csv,
data/committees/ohio_house_assignments.csv.
Template: scripts/viz/template.html. Theme: scripts/viz/d4tp_chart.css (copy of the shared file).

Usage: python3 scripts/build_viz.py
"""
import csv, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_delegation import MEMBERS, SWORN_IN
from flag_overlaps import congress

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def short_committee(name):
    n = re.sub(r"^House ", "", name)
    n = re.sub(r"^(Permanent )?Select (Committee|Subcommittee) on (the )?", "Select: ", n)
    n = re.sub(r"^Committee on (the )?", "", n)
    n = n.replace("Select: Intelligence", "Intelligence")
    # Committees renamed between Congresses keep one name
    n = re.sub(r"^Education and (the )?(Workforce|Labor)$", "Education and Workforce", n)
    n = re.sub(r"^Oversight and (Government Reform|Reform|Accountability)$", "Oversight", n)
    return n


def main():
    summ = {r["member"]: r for r in csv.DictReader(open(f"{ROOT}/output/ohio_house_summary.csv"))}
    sect = {int(r["row_id"]): r for r in csv.DictReader(open(f"{ROOT}/output/ohio_house_trades_sectors.csv"))}
    flags = defaultdict(list)
    for o in csv.DictReader(open(f"{ROOT}/output/ohio_house_overlaps.csv")):
        flags[int(o["row_id"])].append(o)

    # Committee seats per member, by Congress
    seats = defaultdict(lambda: defaultdict(dict))  # member -> committee -> congress -> {sub: title}
    for r in csv.DictReader(open(f"{ROOT}/data/committees/ohio_house_assignments.csv")):
        c = congress(r["snapshot"])
        d = seats[r["member"]][short_committee(r["committee"])].setdefault(c, {})
        d[r["subcommittee"]] = d.get(r["subcommittee"]) or r["title"]

    trades = list(csv.DictReader(open(f"{ROOT}/output/ohio_house_trades.csv")))
    docs, doc_idx = [], {}
    members = []
    asof = max(t["filing_date"] for t in trades)
    for dist, last, first, name, party in MEMBERS:
        s = summ[name]
        start = s["counted_from"]
        rows = []
        for i, t in enumerate(trades):
            if t["member"] != name or not t["transaction_date"][:1].isdigit():
                continue
            if not (start <= t["transaction_date"] <= asof):
                continue
            if t["source_url"] not in doc_idx:
                doc_idx[t["source_url"]] = len(docs)
                docs.append([t["source_url"], t["filing_type"], t["filing_date"]])
            fl = flags.get(i, [])
            seen, why = set(), []
            full = {o["committee"] for o in fl if not o["subcommittee"]}
            # A subcommittee adds nothing when the full committee already covers the industry,
            # unless the member led that subcommittee
            fl = [o for o in fl if not (o["subcommittee"] and o["committee"] in full
                                        and not (re.search(r"chair|ranking", o["title"], re.I)
                                                 and not re.search(r"vice", o["title"], re.I)))]
            for o in fl:
                k = (o["committee"], o["subcommittee"])
                if k in seen:
                    continue
                seen.add(k)
                why.append([short_committee("House " + o["committee"]), o["subcommittee"], o["title"], o["jurisdiction"], o["jurisdiction_sources"].split("|")])
            rows.append({
                "d": t["transaction_date"], "t": t["transaction_type"], "a": t["asset"], "c": t["asset_class"],
                "amt": t["amount_range"], "lo": int(t["amount_low"] or 0),
                "sec": sect[i]["sector"], "basis": sect[i]["sector_basis"], "own": t["owner"],
                "doc": doc_idx[t["source_url"]], "late": int(t["days_to_ptr"]) if t["days_to_ptr"] and int(t["days_to_ptr"]) > 45 else 0,
                "ptr": t["on_ptr"] == "True", "f": why, "note": t["note"]})
        com = []
        for cname, by_c in sorted(seats[name].items(), key=lambda kv: (min(kv[1]), kv[0])):
            com.append({"name": cname, "sub": False,
                        "terms": [{"c": c, "title": by_c[c].get("", "")} for c in sorted(by_c)]})
            # Subcommittee rows: every Appropriations subcommittee (flags there go by subcommittee),
            # and any other subcommittee the member led
            subs = defaultdict(dict)
            for c, d in by_c.items():
                for sub, title in d.items():
                    if sub:
                        subs[sub][c] = title
            for sub, by_sc in sorted(subs.items(), key=lambda kv: min(kv[1])):
                led = any(re.search(r"chair|ranking", t, re.I) and not re.search(r"vice", t, re.I) for t in by_sc.values())
                if "Appropriations" in cname or led:
                    com.append({"name": sub, "sub": True, "terms": [{"c": c, "title": by_sc[c]} for c in sorted(by_sc)]})
        members.append({"name": name, "dist": dist, "party": party, "sworn": SWORN_IN[name], "start": start,
                        "summary": {k: s[k] for k in ("trades", "stock_trades", "fund_trades", "ptr_filings",
                                                       "stock_trades_annual_only", "ptr_trades_over_45_days",
                                                       "years_counted", "trades_per_year")},
                        "committees": com, "trades": rows})
    data = {"asof": asof, "members": members, "docs": docs}
    tpl = open(f"{ROOT}/scripts/viz/template.html").read()
    css = open(f"{ROOT}/scripts/viz/d4tp_chart.css").read()
    html = tpl.replace("/*__D4CSS__*/", css).replace("/*__DATA__*/", "const DATA = " + json.dumps(data, separators=(",", ":")) + ";")
    os.makedirs(f"{ROOT}/dist", exist_ok=True)
    open(f"{ROOT}/dist/index.html", "w").write(html)
    print("dist/index.html", round(len(html) / 1024), "KB;", sum(len(m["trades"]) for m in members), "trades")


if __name__ == "__main__":
    main()
