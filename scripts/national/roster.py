"""Members of the 119th Congress from the 50 states, and their House Clerk filings.

Source: unitedstates/congress-legislators, legislators-current.yaml and
legislators-historical.yaml (in data/committees/). Everyone who served on or after January 3,
2025 is included, so members who left during the Congress are kept. Delegates from DC and the
territories are left out.

House Clerk filings are matched by state, last name and a first name, nickname or middle
name, across the yearly indexes from 2012 on. Senators who served in the House are matched
the same way, so their House-era filings are included.

Writes data/national/members.csv and data/national/house_filings.csv.

Usage: python3 scripts/national/roster.py
"""
import csv, io, json, os, re, sys, unicodedata, xml.etree.ElementTree as ET, zipfile
from datetime import date
from collections import defaultdict
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/data/national"
STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
MEMBER_TYPES = {"O", "A", "P", "T", "H", "X", "G", "E"}  # not candidate filings (C, D, W)


# Common nicknames, so "Michael" on a filing matches "Mike" in the roster
NICK = [("mike", "michael"), ("tom", "thomas"), ("joe", "joseph"), ("jim", "james"), ("jack", "john"),
        ("lizzie", "elizabeth"), ("liz", "elizabeth"), ("beth", "elizabeth"), ("ro", "rohit"), ("bob", "robert"),
        ("rob", "robert"), ("bill", "william"), ("will", "william"), ("dave", "david"), ("dan", "daniel"),
        ("chris", "christopher"), ("chuck", "charles"), ("rick", "richard"), ("dick", "richard"),
        ("andy", "andrew"), ("tony", "anthony"), ("pete", "peter"), ("steve", "stephen"), ("steve", "steven"),
        ("ted", "edward"), ("ed", "edward"), ("jerry", "gerald"), ("greg", "gregory"), ("ken", "kenneth"),
        ("larry", "lawrence"), ("matt", "matthew"), ("nick", "nicholas"), ("pat", "patrick"), ("sam", "samuel"),
        ("tim", "timothy"), ("vern", "vernon"), ("al", "albert"), ("abe", "abraham"), ("ben", "benjamin"),
        ("brad", "bradley"), ("don", "donald"), ("doug", "douglas"), ("fred", "frederick"), ("hank", "henry"),
        ("jeff", "jeffrey"), ("jon", "jonathan"), ("josh", "joshua"), ("kathy", "katherine"), ("kate", "katherine"),
        ("val", "valerie"), ("zach", "zachary"), ("cathy", "catherine"), ("sue", "susan"), ("debbie", "deborah"),
        ("terri", "theresa"), ("buddy", "earl"), ("chip", "charles"), ("trey", "jonathan"), ("randy", "randall"),
        ("rich", "richard"), ("jake", "jacob"), ("gus", "augustus"), ("mo", "morris"), ("jen", "jennifer"),
        ("jim", "jimmy"), ("tom", "tommy"), ("ron", "ronald"), ("ray", "raymond"), ("gabe", "gabriel")]
ALIAS = {}
for a, b in NICK:
    ALIAS.setdefault(a, set()).add(b); ALIAS.setdefault(b, set()).add(a)


def expand(names):
    out = set(names)
    for n in names:
        out |= ALIAS.get(n, set())
    return out | {f[:3] for f in out if len(f) >= 3}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", " ", s).split()


def roster():
    """Everyone who served in the 119th Congress (from January 3, 2025) for one of the 50 states."""
    cur = yaml.safe_load(open(f"{ROOT}/data/committees/legislators-current.yaml"))
    hist = yaml.safe_load(open(f"{ROOT}/data/committees/legislators-historical.yaml"))
    leg = [(l, True) for l in cur] + [(l, False) for l in hist if l["terms"][-1]["end"] > "2025-01-03"]
    out = []
    for l, current in leg:
        t = l["terms"][-1]
        if t["state"] not in STATES:
            continue
        n = l["name"]
        firsts = expand(set(norm(n.get("first"))) | set(norm(n.get("nickname"))) | set(norm(n.get("middle"))))
        lasts = norm(n["last"])
        house_terms = [x for x in l["terms"] if x["type"] == "rep"]
        sen_terms = [x for x in l["terms"] if x["type"] == "sen"]
        # Time in office as merged date ranges, so trades between terms are not counted as in office
        spans = []
        for x in sorted(l["terms"], key=lambda x: x["start"]):
            if spans and x["start"] <= spans[-1][1]:
                spans[-1][1] = max(spans[-1][1], x["end"])
            else:
                spans.append([x["start"], x["end"]])
        out.append({"bioguide": l["id"]["bioguide"], "name": n.get("official_full") or f"{n['first']} {n['last']}",
                    "first": n["first"], "last": n["last"], "nickname": n.get("nickname", ""),
                    "state": t["state"], "chamber": "House" if t["type"] == "rep" else "Senate",
                    "district": t.get("district", ""), "party": t.get("party", "")[:1],
                    "current": current, "left_office": "" if current else t["end"],
                    "sworn": min(x["start"] for x in l["terms"]),       # first day in Congress, either chamber
                    "spans": json.dumps(spans),
                    "house_start": min((x["start"] for x in house_terms), default=""),
                    "senate_start": min((x["start"] for x in sen_terms), default=""),
                    "_firsts": firsts, "_lasts": lasts})
    return out


def house_index():
    for y in range(2012, date.today().year + 1):
        z = f"{ROOT}/data/raw/{y}FD.zip"
        if y == date.today().year and not os.path.exists(z):
            continue   # the House posts the new year's index a few days into January
        with zipfile.ZipFile(z) as zf:
            root = ET.parse(io.BytesIO(zf.read(f"{y}FD.xml"))).getroot()
        for m in root:
            yield {c.tag: (c.text or "").strip() for c in m}


def main():
    os.makedirs(OUT, exist_ok=True)
    mem = roster()
    by_state_last = defaultdict(list)
    for m in mem:
        if m["house_start"]:
            by_state_last[(m["state"], " ".join(m["_lasts"]))].append(m)
    rows, seen, unmatched = [], set(), defaultdict(int)
    for d in house_index():
        if d["FilingType"] not in MEMBER_TYPES or d["DocID"] in seen:
            continue
        st = d.get("StateDst", "")[:2]
        cands = by_state_last.get((st, " ".join(norm(d["Last"]))), [])
        if not cands:
            # compound last names written partly ("Wasserman Schultz" vs "Schultz")
            last = norm(d["Last"])
            cands = [m for (s, l), ms in by_state_last.items() if s == st for m in ms
                     if last and (set(last) & set(m["_lasts"])) and len(" ".join(last)) > 3]
        firsts = expand(set(norm(d["First"])))
        hit = [m for m in cands if firsts & m["_firsts"]]
        if not hit and len(cands) == 1 and norm(d["First"]) and cands[0]["_firsts"] and \
                norm(d["First"])[0][0] in {f[0] for f in cands[0]["_firsts"]}:
            hit = cands  # same first initial, and the only member with that last name in the state
        if len(hit) != 1:
            if cands and d.get("Prefix", "").lower().startswith("hon"):
                unmatched[(st, d["Last"], d["First"])] += 1
            continue
        m = hit[0]
        # Only filings from the years the person was in the House (or the year after, for the last report)
        if d["FilingDate"] and int(d["FilingDate"][-4:]) < int(m["house_start"][:4]):
            continue
        seen.add(d["DocID"])
        rows.append({"bioguide": m["bioguide"], "doc_id": d["DocID"], "filing_type": d["FilingType"],
                     "year": d["Year"], "filing_date": d["FilingDate"], "state_dst": d["StateDst"],
                     "first": d["First"], "last": d["Last"]})
    with open(f"{OUT}/members.csv", "w", newline="") as fh:
        cols = [k for k in mem[0] if not k.startswith("_")]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(mem)
    with open(f"{OUT}/house_filings.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    have = {r["bioguide"] for r in rows}
    reps = [m for m in mem if m["chamber"] == "House"]
    print(len(mem), "members;", len(reps), "House,", len(mem) - len(reps), "Senate")
    print(len(rows), "House filings matched;", sum(r["filing_type"] == "P" for r in rows), "PTRs")
    print("House members with no filings matched:", [m["name"] for m in reps if m["bioguide"] not in have])
    print("Ambiguous or unmatched 'Hon.' rows (top 15):", sorted(unmatched.items(), key=lambda x: -x[1])[:15])


if __name__ == "__main__":
    main()
