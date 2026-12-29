"""Which company a disclosed trade is in, and whether it is an option.

A trade is in a company in data/company/companies.csv when its asset name matches the company's
pattern (filings spell names many ways: "NVIDIA Corporation (NVDA)", "NVIDIACORPORATIONCMN",
"NVDA PUT") or, for stock, when the asset's SEC company number (CIK, from
data/sectors/stock_sic_national.csv) is the company's. Funds are never matched: a fund holds many
companies.
"""
import csv, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPTION_WORDS = re.compile(r"\b(put|puts|call|calls|option|options)\b", re.I)
PUT = re.compile(r"\bputs?\b|\d\s*P\b", re.I)
CALL = re.compile(r"\bcalls?\b|\d\s*C\b", re.I)


def load():
    cos = list(csv.DictReader(open(f"{ROOT}/data/company/companies.csv")))
    pats = [(c["ticker"], re.compile(c["asset_pattern"], re.I)) for c in cos]
    ciks = {c["cik"].zfill(10): c["ticker"] for c in cos}
    sic = {r["asset"]: r["cik"].zfill(10) for r in csv.DictReader(open(f"{ROOT}/data/sectors/stock_sic_national.csv")) if r["cik"]}
    return cos, pats, ciks, sic


def company_of(t, pats, ciks, sic):
    if t["asset_class"] == "Fund":
        return None
    if t["asset_class"] == "Stock" and sic.get(t["asset"]) in ciks:
        return ciks[sic[t["asset"]]]
    for tk, p in pats:
        if p.search(t["asset"]):
            return tk
    return None


def option_kind(t):
    """'' for shares; 'call', 'put' or 'option' (kind not given) for options."""
    text = f"{t['asset']} {t.get('description', '')}"
    if t.get("asset_code") != "OP" and not OPTION_WORDS.search(text):
        return ""
    if re.search(r"short sale", text, re.I) and not OPTION_WORDS.search(t["asset"].replace("Option Type", "")):
        return "option"
    if PUT.search(text) and not CALL.search(text):
        return "put"
    if CALL.search(text) and not PUT.search(text):
        return "call"
    return "option"
