"""Download and parse every House Clerk filing matched in data/national/house_filings.csv.

PDFs are cached in data/national/pdfs/ (not in git; the Clerk's URL is kept for every trade).
Each filing's parse is cached as JSON in data/national/parsed/house/<doc_id>.json, so a rerun
only handles new filings. Parsing uses the same functions as the Ohio build
(scripts/build_delegation.py): electronic PTR tables and annual-report Schedule B.

Usage: python3 scripts/national/house_fetch.py [--workers 6]
"""
import argparse, csv, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from build_delegation import pdf_text, parse_ptr, parse_schedule_b, BASE

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PDFS, PARSED = f"{ROOT}/data/national/pdfs", f"{ROOT}/data/national/parsed/house"
OHIO = f"{ROOT}/data/ptr_pdfs"


def url_for(f):
    sub = "ptr-pdfs" if f["filing_type"] == "P" else "financial-pdfs"
    return f"{BASE}/{sub}/{f['year']}/{f['doc_id']}.pdf"


def local(f):
    name = f"{f['filing_type']}_{f['year']}_{f['doc_id']}.pdf"
    return f"{OHIO}/{name}" if os.path.exists(f"{OHIO}/{name}") else f"{PDFS}/{name}"


def download(f):
    p = local(f)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return True
    r = subprocess.run(["curl", "-sfL", "--retry", "3", "--retry-delay", "2", "-o", p, url_for(f)])
    time.sleep(0.1)
    return r.returncode == 0


def parse(f):
    out = f"{PARSED}/{f['doc_id']}.json"
    if os.path.exists(out):
        return
    p = local(f)
    if not os.path.exists(p):
        json.dump({"doc_id": f["doc_id"], "missing": True}, open(out, "w")); return
    text = pdf_text(p)
    readable = len(text.strip()) > 200
    rows = []
    if readable and f["filing_type"] == "P":
        rows = parse_ptr(text)
    elif readable and f["filing_type"] in ("O", "A", "T"):
        rows = parse_schedule_b(text)
    for r in rows:
        r.pop("open", None)
    json.dump({"doc_id": f["doc_id"], "readable": readable, "url": url_for(f), "rows": rows}, open(out, "w"))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=6); a = ap.parse_args()
    os.makedirs(PDFS, exist_ok=True); os.makedirs(PARSED, exist_ok=True)
    fl = list(csv.DictReader(open(f"{ROOT}/data/national/house_filings.csv")))
    todo = [f for f in fl if not os.path.exists(local(f)) or os.path.getsize(local(f)) == 0]
    print(len(fl), "filings;", len(todo), "to download", flush=True)
    t0 = time.time()
    with ThreadPoolExecutor(4) as ex:   # four at a time, to go easy on the Clerk's server
        for i, ok in enumerate(ex.map(download, todo)):
            if i % 500 == 0:
                print(f"  downloaded {i}/{len(todo)} in {time.time() - t0:.0f}s", flush=True)
    todo = [f for f in fl if not os.path.exists(f"{PARSED}/{f['doc_id']}.json")]
    print(len(todo), "to parse", flush=True)
    with ProcessPoolExecutor(a.workers) as ex:
        for i, _ in enumerate(ex.map(parse, todo, chunksize=8)):
            if i % 1000 == 0:
                print(f"  parsed {i}/{len(todo)} in {time.time() - t0:.0f}s", flush=True)
    print("done in", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
