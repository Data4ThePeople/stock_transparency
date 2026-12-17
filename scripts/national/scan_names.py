"""Fix OCR misreadings in asset names from scanned filings.

OCR drops spaces in all-caps names and swaps look-alike letters ("Holdlngs").
Each name is compared, letters and digits only, with a list of known names:
SEC company names (company_tickers.json and cik-lookup-data.txt, which keeps
names of companies since delisted) and the asset names read from electronic
filings. A name is replaced only by a close match (ratio 90 or more); otherwise
the OCR text is kept as read.
"""
import csv, glob, gzip, json, os, re
from rapidfuzz import process, fuzz

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


SUFFIX = re.compile(r"(THE|INCORPORATED|INC|CORPORATION|CORP|COMPANY|CO|LTD|PLC|LP|LLC|NV|SA|AG|DEL|NEW)+$")


def key(s):
    k = re.sub(r"[^A-Z0-9]", "", s.upper())
    return SUFFIX.sub("", k) or k


def clean_display(s):
    s = re.sub(r"\[[A-Z]{2}\]", "", s)
    s = re.sub(r"\s+", " ", s).strip(" -")
    return s


_vocab = None


def vocab():
    global _vocab
    if _vocab is not None:
        return _vocab
    names = {}
    tick = json.load(open(f"{ROOT}/data/sectors/company_tickers.json"))
    for v in tick.values():
        names.setdefault(key(v["title"]), v["title"])
    for p in glob.glob(f"{ROOT}/data/national/parsed/house/*.json"):
        for r in json.load(open(p)).get("rows", []):
            a = clean_display(r["asset"])
            a = re.sub(r"\s*\([A-Z.\-]{1,6}\)\s*$", "", a)   # drop a trailing ticker
            if 4 <= len(a) <= 80:
                names.setdefault(key(a), a)
    # Every name the SEC has filed under, including companies since delisted
    for line in open(f"{ROOT}/data/sectors/cik-lookup-data.txt", encoding="latin-1"):
        n = line.rsplit(":", 2)[0].strip()
        names.setdefault(key(n), n.title())
    buckets = {}
    for k in names:
        if len(k) >= 4:
            buckets.setdefault(k[:3], []).append(k)
            buckets.setdefault("#" + k[3:6], []).append(k)
    _vocab = (buckets, names)
    return _vocab


def fix(name, cutoff=90):
    """Return (name, corrected?)"""
    k = key(name)
    if len(k) < 5:
        return name, False
    buckets, names = vocab()
    if k in names:
        return names[k], names[k] != name
    cands = buckets.get(k[:3], []) + buckets.get("#" + k[3:6], [])
    m = process.extractOne(k, cands, scorer=fuzz.ratio, score_cutoff=cutoff)
    if m:
        return names[m[0]], True
    return name, False


if __name__ == "__main__":
    import sys
    for n in sys.argv[1:]:
        print(n, "->", fix(n))
