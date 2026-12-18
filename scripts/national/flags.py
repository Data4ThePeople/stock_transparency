"""Committee overlap flags for every member of the 119th Congress, House and Senate.

Uses the method and rules of scripts/flag_overlaps.py (see its docstring), with four additions:
  - A roster snapshot is used for a member only if it lists at least 70% of the most seats that
    member has in any snapshot of the same Congress.
  - Before a new Congress's first complete roster, a seat in that roster counts only if the member
    already held it: in the last complete roster of the previous Congress, or in a partial roster
    of the new Congress dated on or before the trade.
  - A subcommittee seat is listed only for a rule about that subcommittee.
  - A stock of one of the 100 largest US companies by market value (data/committees/company_list.csv)
    is matched by that company's own sourced committee list (data/committees/company_rules.csv),
    not by its industry. Applied to
output/national/trades.csv.gz, data/national/assignments.csv and data/sectors/stock_sic_national.csv.

Writes output/national/overlaps.csv (one row per flagged trade and seat) and
output/national/trade_sectors.csv.gz (the sector of every trade that has one; row_id is the row's
position in trades.csv.gz, counting from 0).

Usage: python3 scripts/national/flags.py
"""
import csv, gzip, os, re, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from flag_overlaps import (sic_sector, fund_sector, seat_sectors, congress, PIPE, PIPE_SIC, CYBER, CYBER_NAMES,
                           load_company_rules, company_hit, company_why, rule_sources)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/output/national"


def main():
    co_cik, co_rules = load_company_rules()
    sic = {r["asset"]: r for r in csv.DictReader(open(f"{ROOT}/data/sectors/stock_sic_national.csv"))}
    snaps = defaultdict(lambda: defaultdict(dict))
    for r in csv.DictReader(open(f"{ROOT}/data/national/assignments.csv")):
        snaps[r["snapshot"]][r["bioguide"]][(r["committee"], r["subcommittee"])] = r["title"]
    size = {d: sum(len(v) for v in m.values()) for d, m in snaps.items()}
    best = defaultdict(int)
    for d, n in size.items():
        best[congress(d)] = max(best[congress(d)], n)
    complete = sorted(d for d, n in size.items() if n >= 0.7 * best[congress(d)])
    by_congress = defaultdict(list)
    for d in complete:
        by_congress[congress(d)].append(d)

    # A snapshot can be complete overall but still missing one member's subcommittee seats. For
    # each member, a snapshot counts only if it lists at least 70% of the most seats that member
    # has in any snapshot of the same Congress.
    most = defaultdict(int)
    for d, mm in snaps.items():
        for b, seats in mm.items():
            most[(b, congress(d))] = max(most[(b, congress(d))], len(seats))

    def seats_on(b, day):
        c = congress(day)
        same = [d for d in by_congress.get(c, []) if len(snaps[d].get(b, {})) >= 0.7 * most[(b, c)]]
        before = [d for d in same if d <= day]
        if before:
            return snaps[before[-1]].get(b, {})
        if not same:
            return {}
        # Early in a Congress, before its first complete roster: a seat in that roster counts only
        # if the member already held it, in the last complete roster of the previous Congress or in
        # an earlier, partial roster of this Congress dated on or before the trade.
        old = [d for d in by_congress.get(c - 1, []) if len(snaps[d].get(b, {})) >= 0.7 * most[(b, c - 1)]]
        held = set(snaps[old[-1]].get(b, {})) if old else set()
        for d in snaps:
            if congress(d) == c and d <= day:
                held |= set(snaps[d].get(b, {}))
        return {k: v for k, v in snaps[same[0]].get(b, {}).items() if k in held}

    out, secs = [], []
    with gzip.open(f"{OUT}/trades.csv.gz", "rt") as fh:
        for i, t in enumerate(csv.DictReader(fh)):
            s = sic.get(t["asset"]) if t["asset_class"] == "Stock" else None
            sector, basis = "", ""
            if s and s["sic"]:
                sector, basis = sic_sector(s["sic"]), f"SEC industry {s['sic']}: {s['sic_description']}"
            elif t["asset_class"] == "Fund":
                sector = fund_sector(t["asset"])
                basis = "Sector fund, by name" if sector else ""
            tags = {sector} if sector else set()
            if s and s["sic"] and any(lo <= int(s["sic"]) <= hi for lo, hi in PIPE_SIC):
                tags.add(PIPE)
            if t["asset_class"] in ("Stock", "Fund") and re.search(CYBER_NAMES, t["asset"], re.I):
                tags.add(CYBER)
            if sector or tags:
                secs.append({"row_id": i, "sector": sector, "sector_basis": basis})
            # The 100 largest companies use their own committee list instead of the industry rule.
            tk = co_cik.get(s["cik"]) if s else None
            # Only single-company stock is flagged. A fund (even a sector fund) holds many
            # companies, so a member's knowledge of one company does little to its price.
            if (not tags and not tk) or t["in_office"] != "True" or t["asset_class"] != "Stock":
                continue
            for (com, sub), title in seats_on(t["bioguide"], t["transaction_date"]).items():
                if tk:
                    r = company_hit(co_rules[tk], com, sub, t["transaction_date"])
                    if r:
                        out.append({"row_id": i, "bioguide": t["bioguide"], "transaction_date": t["transaction_date"],
                                    "transaction_type": t["transaction_type"], "asset": t["asset"],
                                    "asset_class": t["asset_class"], "amount_range": t["amount_range"],
                                    "sector": f"Company: {tk}", "sector_basis": basis, "committee": com,
                                    "subcommittee": sub, "title": title, "why": company_why(r),
                                    "sources": r["sources"]})
                    continue
                # A subcommittee seat is listed only for a rule about that subcommittee; the
                # full-committee seat carries the committee-wide rules.
                full = seat_sectors(com, "") if sub else []
                for ss, why in [x for x in seat_sectors(com, sub) if x not in full]:
                    hit = tags & set(ss)
                    if hit:
                        out.append({"row_id": i, "bioguide": t["bioguide"], "transaction_date": t["transaction_date"],
                                    "transaction_type": t["transaction_type"], "asset": t["asset"],
                                    "asset_class": t["asset_class"], "amount_range": t["amount_range"],
                                    "sector": "; ".join(sorted(hit)), "sector_basis": basis, "committee": com,
                                    "subcommittee": sub, "title": title, "why": why,
                                    "sources": rule_sources(com)})
    with open(f"{OUT}/overlaps.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    with gzip.open(f"{OUT}/trade_sectors.csv.gz", "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(secs[0])); w.writeheader(); w.writerows(secs)
    flagged = {o["row_id"] for o in out}
    per = Counter()
    seen = set()
    for o in out:
        if o["row_id"] not in seen:
            seen.add(o["row_id"]); per[o["bioguide"]] += 1
    print(len(out), "flag rows;", len(flagged), "flagged trades;", len(per), "members with a flag")
    names = {m["bioguide"]: m["name"] for m in csv.DictReader(open(f"{ROOT}/data/national/members.csv"))}
    for b, n in per.most_common(15):
        print(f"  {names[b]:28} {n}")


if __name__ == "__main__":
    main()
