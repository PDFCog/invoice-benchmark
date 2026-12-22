#!/usr/bin/env python3
"""Open baseline: pdfplumber text plus label rules. No AI, no network.

  python3 adapters/rules_baseline.py --pdfs data --out results/rules_baseline

Deliberately generic (looks for common labels). It is the floor a closed engine must beat,
and shows what the six layouts do to simple rules.
"""
import argparse, json, re
from pathlib import Path
import pdfplumber

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
NUM = r"[-\d,]+\.\d{2}"


def amount(s):
    return float(s.replace(",", ""))


def date_of(text):
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        return m.group(0)
    m = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b", text)
    if m:
        a, b, y = int(m[1]), int(m[2]), m[3]
        if "." in m[0] or a > 12:
            d, mo = a, b
        else:
            mo, d = a, b  # slash dates are ambiguous; assume month first
        return f"{y}-{mo:02d}-{d:02d}"
    m = re.search(r"\b(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})\b", text)
    if m and m[2].lower() in MONTHS:
        return f"{m[3]}-{MONTHS[m[2].lower()]:02d}-{int(m[1]):02d}"
    return None


def parse(path):
    with pdfplumber.open(path) as pdf:
        lines = (pdf.pages[0].extract_text() or "").splitlines()
    text = "\n".join(lines)
    out = {"vendor": lines[0].strip() if lines else None}
    m = re.search(r"(?:Invoice No|Invoice #|Inv\. number|Bill number|Reference|Document No):?\s*(\S+)", text, re.I)
    out["invoice_number"] = m[1] if m else None
    out["invoice_date"] = date_of(text)
    cur = None
    for name, sym in (("EUR", "EUR"), ("GBP", "GBP"), ("USD", "$")):
        if sym in text:
            cur = name
            break
    out["currency"] = cur

    def val(label):
        m = re.search(label + r"[^\n]*?(?:\$|EUR |GBP )?(" + NUM + ")", text, re.I)
        return amount(m[1]) if m else None

    out["subtotal"] = val(r"Subtotal")
    out["tax"] = val(r"Tax")
    out["total"] = val(r"\b(?:Grand total|Total payable|Amount due|Balance due|Total)\b")
    items = []
    for ln in lines:
        m = re.match(r"^(.+?)\s+(\d+)\s+(?:\$|EUR |GBP )?(" + NUM + r")\s+(?:\$|EUR |GBP )?(" + NUM + r")$", ln.strip())
        if m:
            items.append({"description": m[1], "quantity": int(m[2]), "unit_price": amount(m[3]), "amount": amount(m[4])})
    out["line_items"] = items
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdfs", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for p in sorted(Path(a.pdfs).glob("*.pdf")):
        (Path(a.out) / f"{p.stem}.json").write_text(json.dumps(parse(p), indent=1))
