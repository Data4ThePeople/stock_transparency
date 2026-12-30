"""Read scanned paper filings that came in since the last run (the daily update).

House: a periodic transaction report (PTR) from 2026 on whose PDF has no text layer is added to
data/national/scan_list.csv and read by scan_read.py into data/national/scanned/. Senate: the
paper PTR list is rebuilt by senate_paper.py, and any filing not read yet is read into
data/national/senate_scanned/. Filings already read are skipped (scan_read caches each one).
build.py grades every scanned row as before; rows graded below C are left off.

Usage: python3 scripts/national/scan_new.py
"""
import csv, json, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scan_read

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = f"{ROOT}/data/national"
FIRST_YEAR = 2026   # earlier scanned PTRs were listed and read by hand when the project was built


def main():
    hf = list(csv.DictReader(open(f"{DATA}/house_filings.csv")))
    lst = list(csv.DictReader(open(f"{DATA}/scan_list.csv")))
    have = {r["doc_id"] for r in lst}
    new = []
    for f in hf:
        if f["filing_type"] != "P" or int(f["year"]) < FIRST_YEAR or f["doc_id"] in have:
            continue
        p = f"{DATA}/parsed/house/{f['doc_id']}.json"
        if not os.path.exists(p):
            continue
        j = json.load(open(p))
        if j.get("missing") or j["readable"]:
            continue
        pdf = f"data/national/pdfs/P_{f['year']}_{f['doc_id']}.pdf"
        n = len(scan_read.pdfium.PdfDocument(f"{ROOT}/{pdf}"))
        new.append({"doc_id": f["doc_id"], "pdf": pdf, "bioguide": f["bioguide"], "pages": n})
    if new:
        with open(f"{DATA}/scan_list.csv", "a", newline="") as fh:
            csv.DictWriter(fh, fieldnames=["doc_id", "pdf", "bioguide", "pages"]).writerows(new)
    print(len(new), "new scanned House PTRs")
    os.chdir(ROOT)   # the lists hold paths from the project folder
    scan_read.batch(f"{DATA}/scan_list.csv", f"{DATA}/scanned", 4)
    subprocess.run([sys.executable, f"{ROOT}/scripts/national/senate_paper.py"], check=True)
    scan_read.batch(f"{DATA}/senate_paper_list.csv", f"{DATA}/senate_scanned", 4)


if __name__ == "__main__":
    main()
