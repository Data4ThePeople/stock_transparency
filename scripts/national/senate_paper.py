"""Download the page images of scanned Senate paper filings (Periodic Transaction
Reports filed on paper), so scan_read.py can read them.

Writes data/national/senate_paper/<report_id>/<n>.gif and senate_paper_list.csv.
Usage: python senate_paper.py
"""
import csv, os, re, time
from senate_fetch import curl, session, SITE, OUT, CACHE

DEST = f"{OUT}/senate_paper"


def main():
    fil = [f for f in csv.DictReader(open(f"{OUT}/senate_filings.csv"))
           if f["kind"] == "paper" and "Periodic Transaction" in f["title"] and f["filing_date"] >= "2014-01-01"]
    print(len(fil), "paper PTRs")
    session()
    out = []
    for k, f in enumerate(fil, 1):
        rid = f["report_id"]
        page_path = f"{CACHE}/{rid}.html"
        if not os.path.exists(page_path):
            p = curl(f"{SITE}/search/view/paper/{rid}/")
            if "filingImage" not in p:
                session(); p = curl(f"{SITE}/search/view/paper/{rid}/")
            if "filingImage" not in p:
                print("no images", rid); continue
            open(page_path, "w").write(p)
            time.sleep(0.5)
        tags = re.findall(r'<img[^>]*filingImage[^>]*>', open(page_path).read())
        imgs = [re.search(r'src="([^"]+)"', t).group(1) for t in tags if 'src="' in t]
        os.makedirs(f"{DEST}/{rid}", exist_ok=True)
        for i, u in enumerate(imgs, 1):
            path = f"{DEST}/{rid}/{i:03d}.gif"
            if not os.path.exists(path):
                os.system(f"curl -s --retry 3 -o '{path}' '{u}'")
        out.append({"doc_id": rid, "pdf": f"{DEST}/{rid}", "bioguide": f["bioguide"], "pages": len(imgs)})
        if k % 50 == 0:
            print(k, flush=True)
    with open(f"{OUT}/senate_paper_list.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["doc_id", "pdf", "bioguide", "pages"]); w.writeheader(); w.writerows(out)
    print(len(out), "filings;", sum(o["pages"] for o in out), "pages")


if __name__ == "__main__":
    main()
