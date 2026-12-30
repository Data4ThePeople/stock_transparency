"""Read scanned paper Periodic Transaction Reports: typed or handwritten rows on the
House (or Senate) paper form, with X marks for the transaction type and amount.

For each page: render, turn it so the text is upright, find the table grid from its
ruled lines, read the text in each cell with OCR, and call a type or amount cell
marked when it holds enough ink after the ruled lines are removed.

Usage: python scan_read.py page <pdf> <page> [debug.png]   (one page, prints rows)
"""
import sys
import re
import numpy as np
import cv2
import pypdfium2 as pdfium
from rapidocr_onnxruntime import RapidOCR

_ocr = None


def ocr():
    global _ocr
    if _ocr is None:
        _ocr = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    return _ocr


def render(pdf, i, scale=3.0):
    img = pdfium.PdfDocument(pdf)[i].render(scale=scale, grayscale=True).to_numpy()
    if img.ndim == 3:
        img = img[..., 0]
    return img


def lines(binv, axis, min_frac):
    """Positions of ruled lines. axis=0: horizontal lines (rows), 1: vertical."""
    h, w = binv.shape
    if axis == 0:
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, int(w * min_frac)), 1))
    else:
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(40, int(h * min_frac))))
    m = cv2.morphologyEx(binv, cv2.MORPH_OPEN, k)
    prof = m.sum(axis=1 - axis) / 255
    idx = np.where(prof > 0)[0]
    out, start = [], None
    for j, v in enumerate(idx):
        if start is None:
            start = prev = v
        elif v - prev > 3:
            out.append((start + prev) // 2)
            start = v
        prev = v
    if start is not None:
        out.append((start + prev) // 2)
    return out, m


DATE_RE = re.compile(r"\b(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{2,4})\b")
WORD_RE = re.compile(r"(?i)transaction|asset|purchase|sale|exchange|name|amount|inc|corp|report")


def page_score(res):
    return sum(c * (3 if DATE_RE.search(t) else 1) for _, t, c in (res or [])
               if DATE_RE.search(t) or WORD_RE.search(t))


def vlines(img):
    binv = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    vl, _ = lines(binv, 1, 0.12)
    v = []
    for x in vl:
        if not v or x - v[-1] > 15:
            v.append(x)
    return v


def upright(img):
    """Pages are printed sideways (and sometimes upside down). Turn the page so the
    table has about 19 column rules (the rows then run across), then so the wide asset column sits on the left."""
    small = cv2.resize(img, None, fx=0.5, fy=0.5)
    best = None
    for rot in (cv2.ROTATE_90_CLOCKWISE, None):
        im = small if rot is None else cv2.rotate(small, rot)
        v = vlines(im)
        if best is None or abs(len(v) - 19) < abs(len(best[1]) - 19):
            best = (rot, v)
    rot, v = best
    if len(v) >= 16:
        widths = np.diff(v)
        widest = int(np.argmax(widths))
        if widest > len(widths) / 2:   # asset column on the right: page is upside down
            rot = cv2.ROTATE_90_COUNTERCLOCKWISE if rot == cv2.ROTATE_90_CLOCKWISE else cv2.ROTATE_180
    return img if rot is None else cv2.rotate(img, rot)


def grid(img):
    binv = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    vl, vmask = lines(binv, 1, 0.12)
    # drop lines closer than 15px (double rules)
    v = []
    for x in vl:
        if not v or x - v[-1] > 15:
            v.append(x)
    return binv, v, vmask


def hlines_in(binv, x0, x1, y0=0):
    crop = binv[y0:, x0:x1]
    w = x1 - x0
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, int(w * 0.6)), 1))
    m = cv2.morphologyEx(crop, cv2.MORPH_OPEN, k)
    idx = np.where(m.sum(axis=1) > 0)[0]
    out, start = [], None
    for v in idx:
        if start is None:
            start = prev = v
        elif v - prev > 3:
            out.append(y0 + (start + prev) // 2); start = v
        prev = v
    if start is not None:
        out.append(y0 + (start + prev) // 2)
    return out, m


AMTS = ["$1,001 - $15,000", "$15,001 - $50,000", "$50,001 - $100,000", "$100,001 - $250,000",
        "$250,001 - $500,000", "$500,001 - $1,000,000", "$1,000,001 - $5,000,000",
        "$5,000,001 - $25,000,000", "$25,000,001 - $50,000,000", "Over $50,000,000"]


def strip_rules(binv):
    """Remove ruled lines and solid fills so only marks and text remain."""
    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (45, 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 45))
    rules = cv2.morphologyEx(binv, cv2.MORPH_OPEN, hk) | cv2.morphologyEx(binv, cv2.MORPH_OPEN, vk)
    rules = cv2.dilate(rules, np.ones((5, 5), np.uint8))
    return cv2.bitwise_and(binv, cv2.bitwise_not(rules))


def ink(marks, x0, x1, y0, y1, pad=4):
    c = marks[y0 + pad:y1 - pad, x0 + pad:x1 - pad]
    if c.size == 0:
        return 0.0
    return float((c > 0).mean())


def norm_date(t):
    m = DATE_RE.search(t.replace("O", "0").replace("o", "0"))
    if not m:
        return ""
    mo, d, y = int(m.group(1)), int(m.group(2)), m.group(3)
    y = int(y) + (2000 if len(y) == 2 else 0)
    if not (1 <= mo <= 12 and 1 <= d <= 31 and 2008 <= y <= __import__('datetime').date.today().year + 1):
        return ""
    return f"{y:04d}-{mo:02d}-{d:02d}"


def read_page(pdf, i, scale=3.0):
    """Rows from one page, plus a quality record."""
    img = upright(render(pdf, i, scale))
    binv, v, _ = grid(img)
    q = {"page": i, "cols": len(v) - 1, "rows": 0, "problem": ""}
    if len(v) < 16:
        q["problem"] = f"grid not found ({len(v)} vertical lines)"
        return [], q
    v = v[-19:] if len(v) > 19 else v
    cols = list(zip(v[:-1], v[1:]))
    n = len(cols)
    # roles by order: owner, asset, P, S, E, date, notified, amounts A..J, (K)
    if n == 17:   # no owner column: asset first
        cols = [None] + cols
    owner, asset, P, S, E, dt, nt = cols[:7]
    amts = cols[7:17]
    k = cols[17] if len(cols) > 17 else None
    ax0, ax1 = asset
    hl, _ = hlines_in(binv, ax0 + 5, ax1 - 5)
    marks = strip_rules(binv)
    # OCR only the text columns (owner through date notified), below the first row rule
    x0 = (owner or asset)[0]; x1 = nt[1]
    top = max(0, hl[0] - 5) if hl else 0
    res, _ = ocr()(img[top:, x0:x1])
    boxes = []
    for pts, t, c in (res or []):
        xs = [p[0] + x0 for p in pts]; ys = [p[1] + top for p in pts]
        boxes.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, t.strip(), c))

    def col_of(x):
        for j, cc in enumerate([owner, asset, P, S, E, dt, nt] + amts + [k]):
            if cc and cc[0] <= x <= cc[1]:
                return j
        return None

    rows = []
    for y0, y1 in zip(hl[:-1], hl[1:]):
        if y1 - y0 < 18:
            continue
        cell = {j: [] for j in range(18)}
        for x, y, t, c in boxes:
            if y0 < y < y1:
                j = col_of(x)
                if j is not None:
                    cell[j].append((x, t, c))
        txt = {j: " ".join(t for _, t, _ in sorted(cell[j])) for j in cell}
        d = norm_date(txt[5])
        if not d:
            continue
        typ = [ink(marks, *cc, y0, y1) if cc else 0 for cc in (P, S, E)]
        am = [ink(marks, *cc, y0, y1) for cc in amts]
        kk = ink(marks, *k, y0, y1) if k else 0
        rows.append({"owner": re.sub(r"[^A-Z]", "", txt[0].upper())[:2], "asset": txt[1],
                     "date": d, "notified": norm_date(txt[6]), "type_ink": [round(x, 3) for x in typ],
                     "amt_ink": [round(x, 3) for x in am], "k_ink": round(kk, 3),
                     "ocr_conf": round(min([c for j in (1, 5) for _, _, c in cell[j]] or [0]), 2),
                     "y": int(y0)})
    q["rows"] = len(rows)
    return rows, q


def decide(r, thresh=0.02):
    """Pick the marked type and amount from the ink readings."""
    # Some forms print an empty box in every cell: measure each cell against the
    # emptiest cells in its row, so only the added X counts as a mark
    t = list(np.array(r["type_ink"]) - min(r["type_ink"]))
    a = list(np.array(r["amt_ink"]) - float(np.median(r["amt_ink"])))
    ti = int(np.argmax(t)); ai = int(np.argmax(a))
    tsort = sorted(t, reverse=True); asort = sorted(a, reverse=True)
    flags = []
    if tsort[0] < thresh:
        flags.append("no type mark")
    if tsort[1] > thresh and tsort[1] > 0.5 * tsort[0]:
        flags.append("two type marks")
    if asort[0] < thresh:
        flags.append("no amount mark")
    if asort[1] > thresh and asort[1] > 0.5 * asort[0]:
        flags.append("two amount marks")
    return ["Purchase", "Sale", "Exchange"][ti], AMTS[ai], flags


AMT_LOW = {1001: 0, 1000: 0, 15001: 1, 50001: 2, 100001: 3, 250001: 4, 500001: 5,
           1000001: 6, 5000001: 7, 25000001: 8}


def read_letter(img):
    """A typed letter instead of the form: section headings (Sales, Purchases,
    Exchanges), then one line per trade with a date and a dollar range."""
    res, _ = ocr()(img)
    if not res:
        return []
    items = sorted((((min(p[1] for p in pts) + max(p[1] for p in pts)) / 2), min(p[0] for p in pts), t.strip())
                   for pts, t, c in res)
    lines_, cur = [], []
    for y, x, t in items:
        if cur and y - cur[-1][0] > 18:
            lines_.append(sorted(cur, key=lambda z: z[1])); cur = []
        cur.append((y, x, t))
    if cur:
        lines_.append(sorted(cur, key=lambda z: z[1]))
    rows, typ = [], ""
    for ln in lines_:
        text = " ".join(t for _, _, t in ln)
        h = re.match(r"\s*(sales?|purchases?|exchanges?)\b", text, re.I)
        if h and not DATE_RE.search(text):
            typ = {"s": "Sale", "p": "Purchase", "e": "Exchange"}[h.group(1)[0].lower()]
            continue
        dpart = next(((x, t) for _, x, t in ln if norm_date(t.replace("//", "/"))), None)
        amt = re.search(r"\$\s*([\d,]+)\s*[-–]", text)
        if dpart and amt and typ:
            name = " ".join(t for _, x, t in ln if x < dpart[0]).strip()
            low = int(amt.group(1).replace(",", "") or 0)
            ai = AMT_LOW.get(low)
            rows.append({"owner": "", "asset": name, "date": norm_date(dpart[1].replace("//", "/")), "notified": "",
                         "type_ink": [float(typ == "Purchase"), float(typ == "Sale"), float(typ == "Exchange")],
                         "amt_ink": [float(j == ai) for j in range(10)], "k_ink": 0, "parent": "",
                         "ocr_conf": 0, "y": int(ln[0][0]), "thresh": 0.5})
        elif rows and not dpart and not amt and ln[0][1] > 0 and text.strip() and len(text) < 60 \
                and not re.search(r"(?i)description|amount|senator|page|\bof\b \d", text):
            if abs(ln[0][0] - rows[-1]["y"]) < 90:   # wrapped asset name
                rows[-1]["asset"] += " " + text.strip()
    return rows


SEN_AMT = [0, 1, 2, 3, 4, 5, None, 6, 7, 8, 9]   # 7th box: spouse asset over $1,000,000


def read_senate_page(path, i):
    """One page image of the Senate paper PTR form (portrait; numbered rows; owner
    written as (S), (DC) or (J) before the asset name)."""
    from PIL import Image
    img0 = np.array(Image.open(path).convert("L"))
    f = 0.8 if img0.shape[0] > 3000 else 1.3
    img0 = cv2.resize(img0, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    # The form is portrait, but some scans are turned sideways: try each turn
    for rot in (None, cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_90_CLOCKWISE):
        img = img0 if rot is None else cv2.rotate(img0, rot)
        binv = cv2.threshold(img, 160, 255, cv2.THRESH_BINARY_INV)[1]
        v = []
        for x in lines(binv, 1, 0.25)[0]:
            if not v or x - v[-1] > 12:
                v.append(x)
        if len(v) == 17 and int(np.argmax(np.diff(v))) == 0:
            v = [max(0, v[0] - 40)] + v   # faint rule between row number and asset: add it back
        if len(v) == 18 and int(np.argmax(np.diff(v))) == 1:
            break
    q = {"page": i, "cols": len(v) - 1, "rows": 0, "problem": ""}
    if len(v) != 18 or int(np.argmax(np.diff(v))) != 1:
        rows = read_letter(img0)
        for rot in (cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_90_CLOCKWISE):
            if rows:
                break
            rows = read_letter(cv2.rotate(img0, rot))
        q["problem"] = "" if rows else f"grid not found ({len(v)} vertical lines)"
        q["layout"] = "letter" if rows else ""
        q["rows"] = len(rows)
        return rows, q
    cols = list(zip(v[:-1], v[1:]))
    asset, P, S, E, dt = cols[1:6]
    amts = cols[6:17]
    hl, _ = hlines_in(binv, asset[0] + 5, asset[1] - 5)
    marks = strip_rules(binv)
    x0, x1 = asset[0], dt[1]
    top = max(0, hl[0] - 5) if hl else 0
    res, _ = ocr()(img[top:, x0:x1])
    boxes = []
    for pts, t, c in (res or []):
        xs = [p[0] + x0 for p in pts]; ys = [p[1] + top for p in pts]
        boxes.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, t.strip(), c))
    rows, parent = [], ""
    for y0, y1 in zip(hl[:-1], hl[1:]):
        if y1 - y0 < 18:
            continue
        a = " ".join(t for x, y, t, c in sorted(boxes) if y0 < y < y1 and asset[0] <= x <= asset[1])
        dtxt = " ".join(t for x, y, t, c in boxes if y0 < y < y1 and dt[0] <= x <= dt[1])
        d = norm_date(dtxt)
        a = re.sub(r"^\s*\d{1,2}\s*(?=\()", "", a)   # row number run into the name
        m = re.match(r"\s*\((S|SP|DC|J|JT)\)\s*(.*)", a)
        own = {"S": "SP", "SP": "SP", "DC": "DC", "J": "JT", "JT": "JT"}[m.group(1)] if m else ""
        name = m.group(2) if m else a
        if not d:
            if name.strip():
                parent = name.strip().rstrip(":")
            continue
        typ = [ink(marks, *cc, y0, y1) for cc in (P, S, E)]
        raw = [ink(marks, *cc, y0, y1) for cc in amts]
        am = [raw[j] for j in range(11) if SEN_AMT[j] is not None]
        name = re.sub(r"^[a-z|]\s+(?=[A-Z(])", "", name.strip())   # stray mark before the name
        rows.append({"owner": own, "asset": name, "date": d, "notified": "",
                     "type_ink": [round(x, 3) for x in typ], "amt_ink": [round(x, 3) for x in am],
                     "k_ink": round(raw[6], 3), "parent": parent,
                     "ocr_conf": 0, "y": int(y0), "thresh": 0.008})
    q["rows"] = len(rows)
    return rows, q


def read_doc(args):
    """Read every page of one filing; cache the result as JSON."""
    import json, os
    doc, pdf, out = args
    path = f"{out}/{doc}.json"
    if os.path.exists(path):
        return doc
    res = {"doc_id": doc, "pages": [], "rows": []}
    try:
        if os.path.isdir(pdf):   # Senate: a folder of page images
            pages = sorted(os.listdir(pdf))
            reader = lambda i: read_senate_page(f"{pdf}/{pages[i]}", i)
        else:
            pages = range(len(pdfium.PdfDocument(pdf)))
            reader = lambda i: read_page(pdf, i)
        for i in range(len(pages)):
            rows, q = reader(i)
            res["pages"].append(q)
            for r in rows:
                r["page"] = i + 1
                r["type"], r["amount"], r["flags"] = decide(r, r.get("thresh", 0.02))
                res["rows"].append(r)
    except Exception as e:
        res["error"] = repr(e)
    json.dump(res, open(path, "w"))
    return doc


def batch(list_csv, out, procs=4):
    """Read every filing in list_csv (columns doc_id, pdf)."""
    import csv, os
    from multiprocessing import Pool
    os.makedirs(out, exist_ok=True)
    jobs = [(r["doc_id"], r["pdf"], out) for r in csv.DictReader(open(list_csv))]
    cv2.setNumThreads(1)
    with Pool(procs) as p:
        for k, d in enumerate(p.imap_unordered(read_doc, jobs), 1):
            if k % 25 == 0:
                print(k, "of", len(jobs), flush=True)



def header_roles(boxes, cols):
    """Work out each column's role from its heading text. Returns a dict role -> column
    index, or None when the headings are not found."""
    def col_at(x):
        for j, (a, b) in enumerate(cols):
            if a <= x <= b:
                return j
        return None
    roles, dates = {}, []
    for x, y, t, c in boxes:
        j = col_at(x)
        if j is None:
            continue
        tl = re.sub(r"[^a-z0-9$/(]", "", t.lower())
        if "purchas" in tl:
            roles.setdefault("P", j)
        elif re.search(r"part[il1]", tl):
            roles.setdefault("partial", j)
        elif tl in ("sale", "sales"):
            roles.setdefault("S", j)
        elif "exchan" in tl:
            roles.setdefault("E", j)
        elif re.search(r"m[mw]/?d", tl):
            dates.append(j)
        elif re.search(r"pro\w{1,2}de|full\w{0,2}a\w{1,2}et|a\w{1,2}etname|ticker|t[il1]cker", tl):
            roles.setdefault("asset", j)
        elif re.match(r"[$s5]1,?00[01]", tl):
            roles.setdefault("A", j)
        elif re.search(r"a\w{1,3}u?nt", tl) and re.search(r"t[il1]t", tl) or "account" in tl:
            roles.setdefault("account", j)
    dates = sorted(set(dates))
    if dates:
        roles["date"] = dates[0]
        if len(dates) > 1:
            roles["notified"] = dates[1]
    # Fill in what the headings did not show, from the form's fixed order
    if "P" not in roles and "S" in roles:
        roles["P"] = roles["S"] - 1   # Purchase is always just left of Sale
    if "S" not in roles and "P" in roles:
        roles["S"] = roles["P"] + 1
    if not {"P", "S", "date"} <= set(roles):
        return None
    first = roles.get("account", -1) + 1
    if ("asset" not in roles or roles["asset"] < first) and roles["P"] > first:
        # the widest column left of Purchase (and right of any account-title column)
        w = [cols[j][1] - cols[j][0] for j in range(first, roles["P"])]
        roles["asset"] = first + int(np.argmax(w))
    if "asset" not in roles:
        return None
    if "A" not in roles:
        roles["A"] = max(roles.get("notified", roles["date"]), roles["date"]) + 1
    # The date columns sit between the last type box and the amounts: trade date, then notified
    last_type = max(roles[k] for k in ("P", "S", "E", "partial") if k in roles)
    between = list(range(last_type + 1, roles["A"]))
    if between:
        roles["date"] = between[0]
        roles["notified"] = between[1] if len(between) > 1 else None
    if roles["A"] + 10 > len(cols):
        return None
    # Columns run asset, type, date, amount from left to right on every form
    if not roles["asset"] < roles["P"] < roles["date"] < roles["A"]:
        return None
    roles["owner"] = roles["asset"] - 1 if roles["asset"] > 0 else None
    return roles


def read_page_headers(pdf, i, scale=3.0):
    """Second pass for pages whose layout differs from the standard form: OCR the
    whole page, find the column headings, and map the columns by name."""
    img0 = render(pdf, i, scale)
    best = None
    for rot in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE, None, cv2.ROTATE_180):
        img = img0 if rot is None else cv2.rotate(img0, rot)
        binv = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
        v = []
        for x in lines(binv, 1, 0.12)[0]:
            if not v or x - v[-1] > 15:
                v.append(x)
        if len(v) < 14:
            continue
        res, _ = ocr()(img)
        boxes = [((min(p[0] for p in pts) + max(p[0] for p in pts)) / 2, (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2,
                  t.strip(), c) for pts, t, c in (res or [])]
        cols = list(zip(v[:-1], v[1:]))
        roles = header_roles(boxes, cols)
        if roles:
            best = (img, binv, cols, roles, boxes)
            break
    q = {"page": i, "rows": 0, "problem": "", "pass": "headers"}
    if not best:
        q["problem"] = "column headings not found"
        return [], q
    img, binv, cols, roles, boxes = best
    a0, a1 = cols[roles["asset"]]
    hl, _ = hlines_in(binv, a0 + 5, a1 - 5)
    marks = strip_rules(binv)
    rows = []
    for y0, y1 in zip(hl[:-1], hl[1:]):
        if y1 - y0 < 18:
            continue
        def text(j):
            if j is None:
                return ""
            c0, c1 = cols[j]
            return " ".join(t for x, y, t, c in sorted(boxes) if y0 < y < y1 and c0 <= x <= c1)
        d = norm_date(text(roles["date"]))
        if not d:
            continue
        typ = [ink(marks, *cols[roles[k]], y0, y1) if k in roles else 0 for k in ("P", "S", "E")]
        am = [ink(marks, *cols[roles["A"] + k], y0, y1) for k in range(10)]
        part = ink(marks, *cols[roles["partial"]], y0, y1) if "partial" in roles else 0
        kk = ink(marks, *cols[roles["A"] + 10], y0, y1) if roles["A"] + 10 < len(cols) else 0
        rows.append({"owner": re.sub(r"[^A-Z]", "", text(roles["owner"]).upper())[:2], "asset": text(roles["asset"]),
                     "date": d, "notified": norm_date(text(roles.get("notified"))) if roles.get("notified") else "",
                     "type_ink": [round(x, 3) for x in typ], "amt_ink": [round(x, 3) for x in am],
                     "k_ink": round(kk, 3), "partial_ink": round(part, 3), "ocr_conf": 0, "y": int(y0)})
    q["rows"] = len(rows)
    return rows, q


def page_bad(rows, q):
    """A first-pass page needs the heading pass when no grid was found or many rows
    have a blank name or a missing or doubled mark."""
    if q.get("problem"):
        return True
    if not rows:
        return False
    bad = sum(bool(r.get("flags")) or len(re.sub(r"\W", "", r["asset"])) < 3 for r in rows)
    return bad / len(rows) > 0.3


def quality(rows):
    return sum(not r["flags"] and len(re.sub(r"\W", "", r["asset"])) >= 3 for r in rows)


def repair_doc(args):
    """Rerun bad pages of a cached filing with the heading pass; keep the better read."""
    import json
    doc, pdf, out = args
    path = f"{out}/{doc}.json"
    j = json.load(open(path))
    if j.get("repaired"):
        return doc, 0
    by_page = {}
    for r in j["rows"]:
        by_page.setdefault(r["page"] - 1, []).append(r)
    fixed = 0
    for q in j["pages"]:
        i = q["page"]
        old = by_page.get(i, [])
        for r in old:
            r.setdefault("flags", [])
        if not page_bad(old, q):
            continue
        try:
            new, q2 = read_page_headers(pdf, i)
        except Exception as e:
            q["repair_error"] = repr(e)
            continue
        for r in new:
            r["page"] = i + 1
            r["type"], r["amount"], r["flags"] = decide(r)
            if r.get("partial_ink", 0) > 0.02 and r["type"] == "Sale":
                r["type"] = "Sale (partial)"
        if quality(new) > quality(old):
            by_page[i] = new
            q.update({"problem": "", "rows": len(new), "pass": "headers"})
            fixed += 1
    j["rows"] = [r for i in sorted(by_page) for r in by_page[i]]
    j["repaired"] = True
    json.dump(j, open(path, "w"))
    return doc, fixed


def repair(list_csv, out, procs=5):
    import csv, os
    from multiprocessing import Pool
    jobs = [(r["doc_id"], r["pdf"], out) for r in csv.DictReader(open(list_csv))
            if os.path.exists(f"{out}/{r['doc_id']}.json") and not os.path.isdir(r["pdf"])]
    cv2.setNumThreads(1)
    total = 0
    with Pool(procs) as p:
        for k, (d, n) in enumerate(p.imap_unordered(repair_doc, jobs), 1):
            total += n
            if k % 50 == 0:
                print(k, "of", len(jobs), "pages fixed", total, flush=True)
    print("pages fixed", total)

if __name__ == "__main__":
    if sys.argv[1] == "page":
        rows, q = read_page(sys.argv[2], int(sys.argv[3]))
        print(q)
        for r in rows:
            print(r["owner"], r["asset"][:40], r["date"], decide(r), r["type_ink"], max(r["amt_ink"]), r["ocr_conf"])
    elif sys.argv[1] == "spage":
        rows, q = read_senate_page(sys.argv[2], 0)
        print(q)
        for r in rows:
            print(r["owner"], r["asset"][:40], r["date"], decide(r, 0.008), r["parent"][:30])
    elif sys.argv[1] == "repair":
        repair(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 5)
    elif sys.argv[1] == "batch":
        batch(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 4)
