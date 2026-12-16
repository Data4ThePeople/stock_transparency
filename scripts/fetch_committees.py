"""Download committee rosters for the Ohio House delegation, once a quarter from 2013 to now.

Source: the unitedstates/congress-legislators project on GitHub, which keeps the current
House and Senate committee rosters (committee-membership-current.yaml) and committee names
(committees-current.yaml). Its git history gives the roster as it stood on any past date.

Writes data/committees/ohio_house_assignments.csv: one row per member, snapshot date,
committee or subcommittee, with the member's title (Chair, Ranking Member) if any.
Also writes data/committees/ohio_house_members.csv with bioguide ids and leadership roles.

Usage: python3 scripts/fetch_committees.py
"""
import csv, json, os, subprocess, sys
from datetime import date
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_delegation import MEMBERS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/data/committees"
REPO = "unitedstates/congress-legislators"
RAW = "https://raw.githubusercontent.com/" + REPO


def gh(path):
    return json.loads(subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True).stdout)


def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        subprocess.run(["curl", "-sfL", "--retry", "3", "-o", path, url], check=True)
    return path


def sha_at(file, day):
    c = gh(f"repos/{REPO}/commits?path={file}&until={day}T00:00:00Z&per_page=1")
    return c[0]["sha"] if c else None


def main():
    os.makedirs(OUT, exist_ok=True)
    # Bioguide ids and leadership roles for the current members
    leg = yaml.safe_load(open(fetch(f"{RAW}/main/legislators-current.yaml", f"{OUT}/legislators-current.yaml")))
    ids = {}
    with open(f"{OUT}/ohio_house_members.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["member", "district", "bioguide", "leadership_roles"])
        for dist, last, first, name, party in MEMBERS:
            hit = [l for l in leg if l["terms"][-1]["type"] == "rep" and l["terms"][-1]["state"] == "OH"
                   and int(l["terms"][-1].get("district", -1)) == int(dist[2:])]
            assert len(hit) == 1 and hit[0]["name"]["last"].lower() == last.lower(), (name, hit)
            ids[hit[0]["id"]["bioguide"]] = name
            roles = "; ".join(f"{r['title']} ({r['start']} to {r.get('end', 'now')})" for r in hit[0].get("leadership_roles", []))
            w.writerow([name, dist, hit[0]["id"]["bioguide"], roles])

    snaps = [date(y, m, 1) for y in range(2013, 2027) for m in (1, 4, 7, 10)] + [date.today()]
    rows = []
    for d in snaps:
        day = d.isoformat()
        ms, cs = sha_at("committee-membership-current.yaml", day), sha_at("committees-current.yaml", day)
        if not ms or not cs:
            continue
        mem = yaml.safe_load(open(fetch(f"{RAW}/{ms}/committee-membership-current.yaml", f"{OUT}/raw/membership-{ms[:10]}.yaml")))
        com = yaml.safe_load(open(fetch(f"{RAW}/{cs}/committees-current.yaml", f"{OUT}/raw/committees-{cs[:10]}.yaml")))
        names = {}
        for c in com:
            if c.get("type") != "house":
                continue
            names[c["thomas_id"]] = (c["name"], "")
            for s in c.get("subcommittees", []):
                names[c["thomas_id"] + s["thomas_id"]] = (c["name"], s["name"])
        for code, people in mem.items():
            if code not in names:
                continue
            for p in people:
                if p.get("bioguide") in ids:
                    cname, sname = names[code]
                    rows.append({"snapshot": day, "member": ids[p["bioguide"]], "committee_code": code,
                                 "committee": cname, "subcommittee": sname, "title": p.get("title", ""),
                                 "source_commit": ms})
        print(day, ms[:10], sum(r["snapshot"] == day for r in rows))
    with open(f"{OUT}/ohio_house_assignments.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
