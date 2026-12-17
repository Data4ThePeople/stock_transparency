"""Find, download and parse Senate financial disclosure reports for everyone in data/national/members.csv
who served in the Senate in the 119th Congress, including those who left.

Source: the Senate's Electronic Financial Disclosure site, https://efdsearch.senate.gov. Its
search page asks each visitor to agree that the reports will not be used for an unlawful
purpose, for a commercial purpose other than news media publishing to the public, for credit
ratings, or to solicit money. This project is news media publishing to the public.

Electronic periodic transaction reports (PTRs) and the transactions part (Part 4b) of
electronic annual reports are read from their HTML tables. Paper filings are scanned images and
are read by scripts/national/scan_read.py (see DATASETS.md).

Writes data/national/senate_filings.csv and caches pages in data/national/senate_html/.

Usage: python3 scripts/national/senate_fetch.py [OH,PA]
"""
import csv, html, json, os, re, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from roster import norm, expand

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = f"{ROOT}/data/national"
CACHE = f"{OUT}/senate_html"
SITE = "https://efdsearch.senate.gov"
JAR = f"{OUT}/.senate_cookies"


def curl(*args):
    r = subprocess.run(["curl", "-s", "--retry", "3", "-c", JAR, "-b", JAR, *args], capture_output=True, text=True)
    return r.stdout


def session():
    if os.path.exists(JAR):
        os.remove(JAR)
    for wait in (0, 30, 120, 300, 600):
        time.sleep(wait)
        page = curl(f"{SITE}/search/home/")
        m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page)
        if m:
            break
    else:
        raise RuntimeError("Senate site did not serve its search page")
    tok = m.group(1)
    curl("-e", f"{SITE}/search/home/", "--data", f"prohibition_agreement=1&csrfmiddlewaretoken={tok}", f"{SITE}/search/home/")
    return next(l.split("\t")[6].strip() for l in open(JAR) if "\tcsrftoken\t" in l)


def search(ct, last, state):
    rows, start = [], 0
    while True:
        args = ["-e", f"{SITE}/search/", "-H", f"X-CSRFToken: {ct}"]
        for k, v in [("start", start), ("length", 100), ("report_types", "[]"), ("filer_types", "[1,5]"),
                     ("submitted_start_date", "01/01/2012 00:00:00"), ("submitted_end_date", ""),
                     ("candidate_state", ""), ("senator_state", state), ("office_id", ""), ("first_name", ""),
                     ("last_name", last), ("csrfmiddlewaretoken", ct)]:
            args += ["--data-urlencode", f"{k}={v}"]
        d = None
        for wait in (5, 30, 120, 300):
            try:
                d = json.loads(curl(*args, f"{SITE}/search/report/data/"))
                break
            except json.JSONDecodeError:   # session expired or the site asked us to slow down
                time.sleep(wait)
                ct = session()
                args[3] = f"X-CSRFToken: {ct}"
                args = [x if not x.startswith("csrfmiddlewaretoken=") else f"csrfmiddlewaretoken={ct}" for x in args]
        if d is None:
            raise RuntimeError(f"Senate search failed for {last}, {state}")
        rows += d["data"]
        start += 100
        time.sleep(0.5)
        if start >= d["recordsTotal"]:
            return rows


def cell(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def tables_after(page, marker, stop=None):
    """Rows of the first table after the marker, only if it comes before the stop text."""
    i = page.find(marker) if marker else 0
    if i < 0:
        return []
    j = page.find("<table", i)
    end = page.find(stop, i) if stop else -1
    if j < 0 or (end >= 0 and j > end):
        return []
    t = page[j: page.find("</table>", j)]
    heads = [cell(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)]
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        tds = [cell(td) for td in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if tds and len(tds) == len(heads):
            out.append(dict(zip(heads, tds)))
    return out


def main():
    os.makedirs(CACHE, exist_ok=True)
    only = set(sys.argv[1].split(",")) if len(sys.argv) > 1 else None   # optional: states to fetch, e.g. OH
    mem = [m for m in csv.DictReader(open(f"{OUT}/members.csv")) if m["chamber"] == "Senate"
           and (only is None or m["state"] in only)]
    ct = session()
    filings, trades = [], []
    for m in mem:
        firsts = expand(set(norm(m["first"])) | set(norm(m["nickname"])))
        cache = f"{CACHE}/search_{m['bioguide']}.json"
        if os.path.exists(cache):
            res = json.load(open(cache))
        else:
            res = search(ct, m["last"], m["state"])
            json.dump(res, open(cache, "w"))
        for r in res:
            name_first = norm(r[0])[:1]
            if name_first and not (expand(set(name_first)) & firsts) and name_first[0][0] != m["first"][:1].lower():
                continue   # another senator or filer with the same last name
            href = re.search(r'href="([^"]+)"', r[3]).group(1)
            title = cell(r[3])
            kind = href.split("/")[3]  # ptr, annual, paper, extension-notice
            rid = href.rstrip("/").split("/")[-1]
            fdate = r[4]
            rec = {"bioguide": m["bioguide"], "report_id": rid, "kind": kind, "title": title,
                   "filing_date": f"{fdate[6:10]}-{fdate[0:2]}-{fdate[3:5]}", "url": SITE + href, "readable": "", "rows": 0}
            if kind in ("ptr", "annual") and "Candidate" not in r[1]:
                path = f"{CACHE}/{rid}.html"
                if not os.path.exists(path) or os.path.getsize(path) < 500:
                    page = curl(SITE + href)
                    if "prohibition_agreement" in page:   # session expired
                        ct = session(); page = curl(SITE + href)
                    open(path, "w").write(page); time.sleep(0.5)
                page = open(path).read()
                rows = (tables_after(page, None) if kind == "ptr"
                        else tables_after(page, "Part 4b. Transactions", "Part 5. Gifts"))
                rec["readable"], rec["rows"] = True, len(rows)
                for x in rows:
                    trades.append({"bioguide": m["bioguide"], "report_id": rid, "kind": kind,
                                   "filing_date": rec["filing_date"], "url": rec["url"], **x})
            elif kind == "paper":
                rec["readable"] = False
            filings.append(rec)
        print(m["name"], m["state"], len(res), "reports", flush=True)
    with open(f"{OUT}/senate_filings.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filings[0])); w.writeheader(); w.writerows(filings)
    cols = sorted({k for t in trades for k in t})
    with open(f"{OUT}/senate_trades_raw.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(trades)
    print(len(filings), "Senate filings;", len(trades), "transaction rows")


if __name__ == "__main__":
    main()
