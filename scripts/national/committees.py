"""Committee and subcommittee seats for every member in data/national/members.csv, once a quarter
from 2013 to now, House and Senate.

Source: unitedstates/congress-legislators git history (committee-membership-current.yaml and
committees-current.yaml), as in scripts/fetch_committees.py.

Writes data/national/assignments.csv.

Usage: python3 scripts/national/committees.py
"""
import csv, os, sys
from datetime import date
import yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fetch_committees import sha_at, fetch, RAW

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAWDIR = f"{ROOT}/data/committees/raw"


def main():
    ids = {m["bioguide"] for m in csv.DictReader(open(f"{ROOT}/data/national/members.csv"))}
    snaps = [date(y, m, 1) for y in range(2013, date.today().year + 1) for m in (1, 4, 7, 10)] + [date.today()]
    rows = []
    for d in snaps:
        day = d.isoformat()
        ms, cs = sha_at("committee-membership-current.yaml", day), sha_at("committees-current.yaml", day)
        if not ms or not cs:
            continue
        mem = yaml.safe_load(open(fetch(f"{RAW}/{ms}/committee-membership-current.yaml", f"{RAWDIR}/membership-{ms[:10]}.yaml")))
        com = yaml.safe_load(open(fetch(f"{RAW}/{cs}/committees-current.yaml", f"{RAWDIR}/committees-{cs[:10]}.yaml")))
        names = {}
        for c in com:
            if c.get("type") not in ("house", "senate"):
                continue
            names[c["thomas_id"]] = (c["type"], c["name"], "")
            for s in c.get("subcommittees", []):
                names[c["thomas_id"] + s["thomas_id"]] = (c["type"], c["name"], s["name"])
        n = 0
        for code, people in mem.items():
            if code not in names:
                continue
            for p in people:
                if p.get("bioguide") in ids:
                    ch, cname, sname = names[code]
                    rows.append({"snapshot": day, "bioguide": p["bioguide"], "chamber": ch, "committee_code": code,
                                 "committee": cname, "subcommittee": sname, "title": p.get("title", "")})
                    n += 1
        print(day, ms[:10], n, flush=True)
    with open(f"{ROOT}/data/national/assignments.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
