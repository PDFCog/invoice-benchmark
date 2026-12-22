#!/usr/bin/env python3
"""PDFCog's built-in `invoice` template through the hosted API, in score.py's format.

  PDFCOG_API_KEY=... python3 adapters/pdfcog_api.py --pdfs data --out results/pdfcog

Each call is one API request on your plan. The template has no vendor field, so vendor is the first
text line of page 1 (same trick as rules_baseline.py). Needs pdfplumber.
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdfcog_api import parse_invoice  # noqa: E402


def money(v):
    return v.get("amount") if isinstance(v, dict) else None


def convert(res, pdf):
    import pdfplumber
    f = res.get("fields", {})
    with pdfplumber.open(pdf) as p:
        first = (p.pages[0].extract_text() or "").splitlines()
    cur = (f.get("total") or {}).get("currency") if isinstance(f.get("total"), dict) else None
    return {"vendor": first[0].strip() if first else None, "invoice_number": f.get("invoiceNumber"),
            "invoice_date": f.get("invoiceDate"), "currency": cur, "subtotal": money(f.get("subtotal")),
            "tax": money(f.get("tax")), "total": money(f.get("total")),
            "shipping": money(f.get("shipping")), "discount": money(f.get("discount")),
            "line_items": [{"description": i["description"], "quantity": i["quantity"], "unit_price": i["unitPrice"],
                            "amount": i["amount"]} for i in res.get("items") or []],
            "checks": res.get("checks")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdfs", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for pdf in sorted(Path(a.pdfs).glob("*.pdf")):
        res = parse_invoice(pdf)
        if "error" in res:
            print("error", pdf.name, res["error"], file=sys.stderr)
            continue
        (Path(a.out) / f"{pdf.stem}.json").write_text(json.dumps(convert(res, pdf), indent=1))
