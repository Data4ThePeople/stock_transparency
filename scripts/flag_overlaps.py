"""Flag trades in industries overseen by a committee or subcommittee the member sat on at the time.

Inputs:
  - output/ohio_house_trades.csv (scripts/build_delegation.py)
  - data/committees/ohio_house_assignments.csv (scripts/fetch_committees.py)
  - data/sectors/stock_sic.csv (scripts/fetch_sectors.py)

Method:
  1. Each stock gets a sector from its SEC industry (SIC) code, using SIC_SECTORS below.
     Each fund whose name names one industry (a "sector fund", such as a health care ETF)
     gets that sector from its name. Broad funds, bonds and other assets get no sector.
  2. A member's seats for a trade come from the quarterly roster snapshot in effect on the trade
     date: the latest complete snapshot on or before it in the same Congress, or the first complete
     one after it when the Congress has just begun.
  3. COMMITTEE_SECTORS below lists the sectors each committee or subcommittee oversees, from the
     House and Senate rules on committee jurisdiction. A full-committee seat counts for the whole
     committee's list. Appropriations counts only by subcommittee, because its subcommittees
     each write one spending bill.
  4. A trade is flagged when its sector is on the list for one of the member's seats.
  5. The 100 largest US companies by market value skip steps 1, 3 and 4: each has its own
     researched list of committees (data/committees/company_rules.csv), matched by the
     company's SEC CIK (load_company_rules, company_hit below).

A flag means an overlap between a trade and a committee's subject area. It is not a finding that
the member broke a rule or acted on inside information.

Writes output/ohio_house_overlaps.csv (one row per flagged trade and seat),
data/sectors/sector_rules.csv and data/committees/committee_sector_rules.csv.

Usage: python3 scripts/flag_overlaps.py
"""
import csv, os, re
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FIN, INS, RE_, HEALTH, DRUGS, ENERGY, MINING, DEFENSE, TECH, TELECOM, TRANSPORT, CONSTR, FOOD, CHEM, EDU = (
    "Banking and finance", "Insurance", "Real estate and homebuilding", "Health services and insurance",
    "Drugs and medical devices",
    "Energy and utilities", "Mining and metals", "Defense and aerospace", "Technology",
    "Telecom and media", "Transportation", "Construction and engineering", "Food and agriculture",
    "Chemicals", "Education")
# Narrower tags a trade can carry on top of its sector, for committees with a narrow subject
PIPE, CYBER = "Pipelines", "Cybersecurity"
PIPE_SIC = [(4610, 4619), (4922, 4923)]
CYBER_NAMES = r"cyber|palo alto|fireeye|mandiant|crowdstrike|fortinet|zscaler|sentinelone|okta|check point"

# (low SIC, high SIC, sector); first match wins. Health insurers (6324) are health services.
# Health care funds keep one label of their own (funds are never flagged).
HEALTH_FUND = "Health care"
SIC_SECTORS = [
    (1520, 1531, RE_), (6500, 6599, RE_), (6798, 6798, RE_),
    (6324, 6324, HEALTH), (6300, 6499, INS),
    (6000, 6299, FIN), (6700, 6799, FIN),
    (2833, 2836, DRUGS), (3841, 3851, DRUGS), (5047, 5047, DRUGS), (5122, 5122, DRUGS),
    (5912, 5912, HEALTH), (8000, 8099, HEALTH),
    (1200, 1399, ENERGY), (2911, 2999, ENERGY), (3533, 3533, ENERGY), (4610, 4619, ENERGY),
    (4900, 4991, ENERGY), (5171, 5172, ENERGY),
    (1000, 1099, MINING), (1400, 1499, MINING), (3310, 3399, MINING),
    (3720, 3729, DEFENSE), (3760, 3769, DEFENSE), (3795, 3795, DEFENSE), (3812, 3812, DEFENSE),
    (3480, 3489, DEFENSE),
    (3570, 3579, TECH), (3661, 3679, TECH), (7370, 7379, TECH),
    (4800, 4899, TELECOM), (2711, 2741, TELECOM), (7810, 7819, TELECOM),
    (3710, 3716, TRANSPORT), (3740, 3743, TRANSPORT), (4000, 4799, TRANSPORT),
    (1540, 1799, CONSTR), (8711, 8711, CONSTR),
    (100, 999, FOOD), (2000, 2099, FOOD), (2870, 2879, FOOD), (5140, 5159, FOOD),
    (2800, 2829, CHEM), (2840, 2869, CHEM), (2880, 2899, CHEM),
    (8200, 8299, EDU),
]

# Fund names that name one industry. Funds with bond or income words are left out.
FUND_SECTORS = [
    (r"health ?care|biotech|pharma|medical|life sciences", HEALTH_FUND),
    (r"\benergy\b|\boil\b|natural gas|\bmlp\b|alerian|utilities", ENERGY),
    (r"financial|\bbanks?\b|regional bank|broker", FIN),
    (r"insurance", INS),
    (r"real estate|\breit\b|homebuilder", RE_),
    (r"technology|\btech\b|semiconductor|cloud|cyber ?security|internet|software", TECH),
    (r"aerospace|defense", DEFENSE),
    (r"materials|metals|mining|miners", MINING),
    (r"communication services|telecom", TELECOM),
    (r"transportation|airline", TRANSPORT),
    (r"agribusiness|agriculture", FOOD),
]
FUND_EXCLUDE = r"bond|income|treasury|muni|loan|credit|target|retirement|balanced|allocation"

# (committee name pattern, subcommittee pattern or "" for the full committee, sectors, why)
COMMITTEE_SECTORS = [
    (r"Agriculture$", "", [FOOD], "Farm programs, food and nutrition, agricultural chemicals"),
    (r"Armed Services", "", [DEFENSE], "Defense Department programs and weapons buying"),
    (r"Financial Services", "", [FIN, INS, RE_], "Banks, securities, insurance, housing finance"),
    (r"Energy and Commerce", "", [ENERGY, HEALTH, DRUGS, TELECOM, TECH, CHEM],
     "Energy, health care and drugs, telecom, internet commerce, chemicals and consumer protection"),
    (r"Energy and Commerce", r"Consumer Protection|Digital Commerce", [TECH, TRANSPORT],
     "Online commerce, consumer products, motor vehicle safety"),
    (r"Ways and Means", "", [HEALTH], "Taxes and trade; matched here for Medicare's payroll-funded hospital insurance"),
    (r"Transportation and Infrastructure", "", [TRANSPORT, CONSTR],
     "Highways, aviation, rail, shipping and public works"),
    (r"Transportation and Infrastructure", r"Pipelines", [PIPE], "Pipeline safety"),
    (r"Natural Resources", "", [ENERGY, MINING], "Oil, gas, coal and mining on public lands"),
    (r"Science, Space", "", [DEFENSE, ENERGY], "Space programs, federal research, energy research"),
    (r"Homeland Security$", "", [CYBER], "Border and transportation security, cybersecurity"),
    (r"Intelligence", "", [DEFENSE, CYBER], "Intelligence agencies, including Defense Department intelligence programs, and cybersecurity"),
    (r"Education", "", [EDU], "Schools, colleges and student loans"),
    (r"Education", r"Health, Employment", [HEALTH], "Employer health plans"),
    (r"Veterans", "", [HEALTH, DRUGS], "Veterans' health care"),
    (r"Judiciary", r"Intellectual Property|Internet", [TECH, DRUGS],
     "Patents, copyright and the internet"),
    (r"Oversight", r"Health ?Care|Healthcare", [HEALTH, DRUGS], "Oversight of federal health programs"),
    (r"Oversight", r"Energy Policy", [ENERGY], "Oversight of energy policy"),
    (r"Oversight", r"Cybersecurity, Information Technology", [TECH], "Federal technology and cybersecurity"),
    (r"Oversight", r"Transportation and Public Assets", [TRANSPORT], "Oversight of transportation agencies"),
    # Senate committees
    (r"Agriculture, Nutrition", "", [FOOD], "Farm programs, food and nutrition, agricultural chemicals"),
    (r"Banking, Housing", "", [FIN, RE_], "Banks, securities, housing finance"),
    (r"Commerce, Science, and Transportation", "", [TELECOM, TECH, TRANSPORT],
     "Telecom, internet commerce, aviation, rail, shipping and consumer products"),
    (r"Environment and Public Works", "", [CONSTR, TRANSPORT, CHEM], "Highways, public works and the EPA"),
    (r"Committee on Finance$", "", [HEALTH, DRUGS], "Taxes and trade; matched here for Medicare and Medicaid"),
    (r"Health, Education, Labor", "", [HEALTH, DRUGS], "Health care, drugs and medical devices"),
    (r"Homeland Security and Governmental", "", [CYBER], "Border and transportation security, cybersecurity"),
    (r"Judiciary", r"Privacy, Technology", [TECH], "Technology and privacy law"),
    (r"Appropriations", r"^Agriculture", [FOOD, DRUGS], "Spending for USDA and the FDA"),
    (r"Appropriations", r"^Commerce, Justice, Science", [DEFENSE], "Spending for NASA and the Commerce Department"),
    (r"Appropriations", r"^Defense", [DEFENSE], "Defense spending"),
    (r"Appropriations", r"^Energy and Water", [ENERGY], "Spending for the Energy Department and Army Corps"),
    (r"Appropriations", r"^Financial Service", [FIN, INS, TELECOM], "Spending for Treasury, the SEC and the FCC"),
    (r"Appropriations", r"^Homeland Security", [CYBER], "Homeland Security spending"),
    (r"Appropriations", r"^Interior", [ENERGY, MINING, CHEM], "Spending for Interior and the EPA"),
    (r"Appropriations", r"^Labor, Health", [HEALTH, EDU], "Spending for health agencies other than the FDA, and for education"),
    (r"Appropriations", r"^Military Construction", [CONSTR, HEALTH, DRUGS], "Military construction and veterans' health spending"),
    (r"Appropriations", r"^Transportation", [TRANSPORT, CONSTR], "Spending for transportation and HUD"),
]


def sic_sector(sic):
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return ""
    return next((sec for lo, hi, sec in SIC_SECTORS if lo <= s <= hi), "")


def fund_sector(name):
    if re.search(FUND_EXCLUDE, name, re.I):
        return ""
    hits = {sec for pat, sec in FUND_SECTORS if re.search(pat, name, re.I)}
    return hits.pop() if len(hits) == 1 else ""


def congress(day):
    y = int(day[:4])
    if y % 2 == 1 and day[5:] < "01-03":
        y -= 1
    return (y - 1789) // 2 + 1


def seat_sectors(committee, sub):
    sub = re.sub(r"^Departments? of (the )?", "", sub or "")  # Senate subcommittee names
    out = []
    for cpat, spat, secs, why in COMMITTEE_SECTORS:
        if not re.search(cpat, committee):
            continue
        if spat == "" and "Appropriations" in committee:
            continue
        if spat == "" or (sub and re.search(spat, sub)):
            out.append((secs, why))
    return out


def load_company_rules():
    """The 100 largest US companies by market value each have their own committee list, researched
    and sourced one by one (data/committees/company_rules.csv). Returns ({cik: ticker}, {ticker: rules})."""
    ciks, rules = {}, defaultdict(list)
    for r in csv.DictReader(open(f"{ROOT}/data/committees/company_list.csv")):
        for c in r["ciks"].split("|"):
            ciks[c] = r["ticker"]
    for r in csv.DictReader(open(f"{ROOT}/data/committees/company_rules.csv")):
        r["subs"] = set(filter(None, r["subcommittees"].split("|")))
        rules[r["ticker"]].append(r)
    return ciks, rules


def company_hit(rules, com, sub, day):
    """The best company rule that one seat matches on a trade date, or None.

    A rule with scope "committee" (a jurisdiction match outside Appropriations, or a hearing the full
    committee held) counts for the full-committee seat, and for the subcommittee seats it lists. A
    rule with scope "subcommittees" (Appropriations, or a hearing a subcommittee held) counts only
    for the subcommittee seats it lists. Each rule applies from its start date (for a hearing or
    report, the start of the Congress in which it happened) to its end date, if any."""
    ok = [r for r in rules if r["committee"] == com and r["from"] <= day and (not r["to"] or day <= r["to"])
          and ((sub in r["subs"]) if sub else r["scope"] == "committee")]
    ok.sort(key=lambda r: (r["confidence"] != "high", r["ground"] != "company oversight"))
    return ok[0] if ok else None


# The written rules the industry mapping is drawn from, linked from each industry-rule flag. Each
# committee's link opens at its own clause (data/committees/committee_rule_links.csv); a committee
# not listed there gets the whole House or Senate rules.
HOUSE_RULES = "https://rules.house.gov/sites/evo-subsites/rules.house.gov/files/documents/houserules119thupdated.pdf"
SENATE_RULES = "https://www.rules.senate.gov/download/the-rules-of-the-senate-117th"
RULE_LINKS = {r["committee"]: r["url"] for r in csv.DictReader(open(f"{ROOT}/data/committees/committee_rule_links.csv"))}


def rule_sources(committee):
    return RULE_LINKS.get(committee) or (SENATE_RULES if committee.startswith("Senate") else HOUSE_RULES)


def company_why(r):
    return r["why"] + (" (weaker match)" if r["confidence"] != "high" else "")


def main():
    co_cik, co_rules = load_company_rules()
    sic ={r["asset"]: r for r in csv.DictReader(open(f"{ROOT}/data/sectors/stock_sic.csv"))}
    # Roster snapshots. Snapshots taken while a new Congress is still filling its committees are
    # incomplete; a snapshot counts as complete when it has at least 70% of the most rows any
    # snapshot in that Congress has.
    snaps = defaultdict(lambda: defaultdict(dict))  # snapshot -> member -> {(committee, sub): title}
    for r in csv.DictReader(open(f"{ROOT}/data/committees/ohio_house_assignments.csv")):
        snaps[r["snapshot"]][r["member"]][(r["committee"], r["subcommittee"])] = r["title"]
    size = {d: sum(len(v) for v in m.values()) for d, m in snaps.items()}
    best = defaultdict(int)
    for d, n in size.items():
        best[congress(d)] = max(best[congress(d)], n)
    complete = sorted(d for d, n in size.items() if n >= 0.7 * best[congress(d)])

    def seats_on(member, day):
        """Seats from the latest complete snapshot on or before the day in the same Congress,
        or else the first complete snapshot after it in that Congress."""
        same = [d for d in complete if congress(d) == congress(day)]
        before = [d for d in same if d <= day]
        pick = before[-1] if before else (same[0] if same else None)
        return snaps[pick].get(member, {}) if pick else {}

    trades = list(csv.DictReader(open(f"{ROOT}/output/ohio_house_trades.csv")))
    out = []
    for i, t in enumerate(trades):
        t["row_id"] = i
        sector, basis = "", ""
        if t["asset_class"] == "Stock" and t["asset"] in sic and sic[t["asset"]]["sic"]:
            s = sic[t["asset"]]
            sector, basis = sic_sector(s["sic"]), f"SEC industry {s['sic']}: {s['sic_description']}"
        elif t["asset_class"] == "Fund":
            sector = fund_sector(t["asset"])
            basis = "Sector fund, by name" if sector else ""
        tags = {sector} if sector else set()
        if t["asset_class"] == "Stock" and t["asset"] in sic and sic[t["asset"]]["sic"]:
            if any(lo <= int(sic[t["asset"]]["sic"]) <= hi for lo, hi in PIPE_SIC):
                tags.add(PIPE)
        if t["asset_class"] in ("Stock", "Fund") and re.search(CYBER_NAMES, t["asset"], re.I):
            tags.add(CYBER)
        t["sector"], t["sector_basis"] = sector, basis
        tk = co_cik.get(sic[t["asset"]]["cik"]) if t["asset_class"] == "Stock" and t["asset"] in sic else None
        # Only single-company stock is flagged; funds hold many companies
        if (not tags and not tk) or t["in_office"] != "True" or t["asset_class"] != "Stock":
            continue
        for (com, sub), title in seats_on(t["member"], t["transaction_date"]).items():
            if tk:
                r = company_hit(co_rules[tk], com, sub, t["transaction_date"])
                if r:
                    out.append({"row_id": i, "member": t["member"], "transaction_date": t["transaction_date"],
                                "transaction_type": t["transaction_type"], "asset": t["asset"],
                                "asset_class": t["asset_class"], "amount_range": t["amount_range"],
                                "sector": f"Company: {tk}", "sector_basis": basis, "congress": congress(t["transaction_date"]),
                                "committee": com.replace("House ", ""), "subcommittee": sub, "title": title,
                                "jurisdiction": company_why(r), "jurisdiction_sources": r["sources"],
                                "doc_id": t["doc_id"], "source_url": t["source_url"]})
                continue
            for secs, why in seat_sectors(com, sub):
                hit = tags & set(secs)
                if hit:
                    out.append({"row_id": i, "member": t["member"], "transaction_date": t["transaction_date"],
                                "transaction_type": t["transaction_type"], "asset": t["asset"],
                                "asset_class": t["asset_class"], "amount_range": t["amount_range"], "sector": "; ".join(sorted(hit)),
                                "sector_basis": basis, "congress": congress(t["transaction_date"]),
                                "committee": com.replace("House ", ""), "subcommittee": sub, "title": title,
                                "jurisdiction": why, "jurisdiction_sources": rule_sources(com),
                                "doc_id": t["doc_id"], "source_url": t["source_url"]})
    with open(f"{ROOT}/output/ohio_house_overlaps.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    with open(f"{ROOT}/output/ohio_house_trades_sectors.csv", "w", newline="") as fh:
        cols = ["row_id", "member", "transaction_date", "asset", "asset_class", "sector", "sector_basis"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(trades)
    with open(f"{ROOT}/data/sectors/sector_rules.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["sic_low", "sic_high", "sector"]); w.writerows(SIC_SECTORS)
    with open(f"{ROOT}/data/committees/committee_sector_rules.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["committee", "subcommittee", "sectors", "jurisdiction"])
        for c, s, secs, why in COMMITTEE_SECTORS:
            w.writerow([c.strip("^$"), s.strip("^") or "(full committee)", "; ".join(secs), why])
    n = len({o["row_id"] for o in out})
    print(len(out), "flag rows;", n, "flagged trades")
    by = defaultdict(set)
    for o in out:
        by[o["member"]].add(o["row_id"])
    for m, ids in sorted(by.items(), key=lambda x: -len(x[1])):
        print(f"  {m:16} {len(ids)}")


if __name__ == "__main__":
    main()
