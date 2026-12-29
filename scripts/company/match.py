"""Which company a disclosed trade is in, and whether it is an option.

A trade is in a company in data/company/companies.csv when its asset name matches the company's
pattern and not its exclude pattern (filings spell names many ways: "NVIDIA Corporation (NVDA)",
"NVIDIACORPORATIONCMN", "NVDA PUT"), or, for stock, when the asset's SEC company number (CIK, from
data/sectors/stock_sic_national.csv) is one of the company's (a company can have more than one,
such as Exxon's new holding company). A fund is matched only to its own entry (kind "etf", such
as XLE); a company's entry never matches a fund, since a fund holds many companies.
"""
import csv, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPTION_WORDS = re.compile(r"\b(put|puts|call|calls|option|options)\b", re.I)
PUT = re.compile(r"\bputs?\b|\d\s*P\b", re.I)
CALL = re.compile(r"\bcalls?\b|\d\s*C\b", re.I)


def load():
    cos = list(csv.DictReader(open(f"{ROOT}/data/company/companies.csv")))
    pats = [(c["ticker"], c["kind"], re.compile(c["asset_pattern"], re.I),
             re.compile(c["exclude_pattern"], re.I) if c["exclude_pattern"] else None) for c in cos]
    ciks = {k.zfill(10): c["ticker"] for c in cos for k in c["cik"].split("|") if k}
    sic = {}
    for r in csv.DictReader(open(f"{ROOT}/data/sectors/stock_sic_national.csv")):
        if r["cik"]:
            sic[r["asset"]] = r["cik"].zfill(10)
        if r["ticker"]:
            sic["\0" + r["asset"]] = r["ticker"]   # the ticker, under a key no asset name has
    return cos, pats, ciks, sic


# A ticker in parentheses at the end of a name: "Vanguard FTSE Developed Markets ETF (VEA)"
PAREN = re.compile(r"\(([A-Za-z]{1,5}(?:[.\-][A-Za-z])?)\)\s*$")


def auto_ticker(t, sic):
    """For a trade not in the hand-made list: the ticker of a stock (from its SEC match), of an
    ETF (a ticker in parentheses; five-letter tickers ending in X are mutual funds and are left
    out), or of an option on a stock (a ticker in parentheses). '' when there is none."""
    c = t["asset_class"]
    if c == "Stock":
        return sic.get("\0" + t["asset"], "")
    m = PAREN.search(t["asset"].strip())
    if not m:
        return ""
    tk = m.group(1).upper().replace(".", "-")
    if c == "Fund":
        return "" if len(tk) == 5 and tk.endswith("X") else tk
    if c == "Other" and option_kind(t):
        return tk
    return ""


def company_of(t, pats, ciks, sic):
    fund = t["asset_class"] == "Fund"
    if t["asset_class"] == "Stock" and sic.get(t["asset"]) in ciks:
        return ciks[sic[t["asset"]]]
    for tk, kind, p, ex in pats:
        if fund and kind != "etf":
            continue
        if p.search(t["asset"]) and not (ex and ex.search(t["asset"])):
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
