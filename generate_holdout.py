#!/usr/bin/env python3
"""Held-out invoices: written apart from generate.py, with layouts the engine was NOT tuned on.

  python3 generate_holdout.py --out holdout --count 120 --seed 11

Do not change the engine by looking at these files one by one; only read the scores. When the
engine is tuned against this set, write a new held-out generator.

Differences from generate.py: right-aligned numbers, ruled grid tables, descriptions that wrap
to a second line, European number format (1.234,56) with DMY dates, a currency column instead of
a prefix, a bill-to block and a due date above the table, tables that run onto page 2,
Times and Courier fonts, and other header words (Particulars, Units, Price each, Net).
"""
import argparse, json, random
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SELLERS = ["Quarry Hill Analytics", "Lindqvist Maskin AB", "Harbourside Catering Co", "Verde Solar GmbH",
           "Pine & Pixel LLC", "Fennwick Legal Services", "Copperleaf Media", "Basalt Engineering"]
GOODS = ["Annual maintenance contract for the north site", "Replacement filter cartridges", "On-site technician visit",
         "Data migration (phase two)", "Catering for quarterly review", "Solar panel inspection", "Legal review of supply agreement",
         "Stock photography licence", "Server rack rental", "Calibration of pressure sensors"]
HEADS = [("Particulars", "Units", "Price each", "Net"), ("Description", "Hours", "Rate", "Amount"),
         ("Product / service", "Qty", "Unit cost", "Total"), ("Item description", "No.", "Price", "Value")]
TOTAL_LABELS = ["Total due", "Invoice total", "Total amount", "Amount payable"]
NUMBER_LABELS = ["Invoice number", "Invoice no.", "INVOICE #", "Invoice Number"]
FONTS = [("Times-Roman", "Times-Bold"), ("Courier", "Courier-Bold"), ("Helvetica", "Helvetica-Bold")]
STYLES = 5


def fmt(v, euro):
    s = f"{v:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") if euro else s


def truth(rng, i):
    style = i % STYLES
    n = rng.randint(2, 30) if style == 4 else rng.randint(1, 7)
    items = []
    for _ in range(n):
        q = rng.randint(1, 40)
        p = round(rng.uniform(1, 2500), 2)
        items.append({"description": rng.choice(GOODS), "quantity": q, "unit_price": p, "amount": round(q * p, 2)})
    sub = round(sum(x["amount"] for x in items), 2)
    rate = rng.choice([0, 7, 19, 21, 25]) if style == 2 else rng.choice([0, 5, 8.5, 10])
    tax = round(sub * rate / 100, 2)
    d, m = rng.randint(1, 28), rng.randint(1, 12)
    return {"id": f"hold{i:04d}", "vendor": rng.choice(SELLERS), "invoice_number": f"{rng.randint(2024, 2026)}-{rng.randint(1, 9999):04d}",
            "invoice_date": f"2026-{m:02d}-{d:02d}", "currency": "EUR" if style == 2 else rng.choice(["USD", "GBP"]),
            "line_items": items, "subtotal": sub, "tax_rate_percent": rate, "tax": tax, "total": round(sub + tax, 2), "style": style}


def draw(t, path, rng):
    w, h = A4
    c = canvas.Canvas(str(path), pagesize=A4)
    reg, bold = rng.choice(FONTS)
    s = t["style"]
    euro = s == 2
    heads = rng.choice(HEADS)
    y0, m0, d0 = t["invoice_date"].split("-")
    date = f"{d0}.{m0}.{y0}" if euro else rng.choice([t["invoice_date"], f"{['January','February','March','April','May','June','July','August','September','October','November','December'][int(m0)-1]} {int(d0)}, {y0}"])
    # header block: seller right, meta left (opposite of generate.py)
    c.setFont(bold, 16)
    c.drawRightString(w - 40, h - 50, t["vendor"])
    c.setFont(reg, 9)
    c.drawRightString(w - 40, h - 64, "1 Example Street, Example City")
    c.setFont(bold, 22)
    c.drawString(40, h - 60, "INVOICE")
    c.setFont(reg, 10)
    c.drawString(40, h - 90, f"{rng.choice(NUMBER_LABELS)}: {t['invoice_number']}")
    c.drawString(40, h - 104, f"Invoice date: {date}")
    c.drawString(40, h - 118, "Due date: on receipt")
    c.drawString(40, h - 145, "Bill to")
    c.drawString(40, h - 159, "Example Customer Ltd, 99 Sample Road")
    cols = [40, 330, 400, 500]  # last two right-aligned at their right edge
    right = [None, 370, 480, w - 40]
    y = h - 200

    def head(y):
        c.setFont(bold, 10)
        c.drawString(cols[0], y, heads[0])
        c.drawRightString(right[1], y, heads[1])
        c.drawRightString(right[2], y, heads[2] + ("" if s != 3 else f" ({t['currency']})"))
        c.drawRightString(right[3], y, heads[3] + ("" if s != 3 else f" ({t['currency']})"))
        if s == 1:
            c.rect(36, y - 5, w - 72, 16)
        c.setFont(reg, 10)

    head(y)
    pre = "" if s == 3 else {"USD": "$", "GBP": "£", "EUR": ""}[t["currency"]]
    post = " EUR" if euro else ""
    for it in t["line_items"]:
        desc = it["description"]
        wrap = s in (0, 4) and len(desc) > 30
        need = 30 if wrap else 16
        if y - need < 120:
            c.showPage(); y = h - 60; head(y)
        y -= 16
        first, rest = (desc[:desc.rfind(" ", 0, 30)], desc[desc.rfind(" ", 0, 30) + 1:]) if wrap else (desc, "")
        c.drawString(cols[0], y, first)
        c.drawRightString(right[1], y, str(it["quantity"]))
        c.drawRightString(right[2], y, pre + fmt(it["unit_price"], euro) + post)
        c.drawRightString(right[3], y, pre + fmt(it["amount"], euro) + post)
        if s == 1:
            c.rect(36, y - 5, w - 72, 16)
        if rest:
            y -= 12
            c.drawString(cols[0], y, rest)
    y -= 30
    if y < 100:
        c.showPage(); y = h - 80
    tax_label = ("VAT" if euro else "Sales tax") + f" {fmt(t['tax_rate_percent'], euro).rstrip('0').rstrip(',.') if t['tax_rate_percent'] % 1 else int(t['tax_rate_percent'])}%"
    for label, v, f in (("Net total" if euro else "Subtotal", t["subtotal"], reg), (tax_label, t["tax"], reg), (rng.choice(TOTAL_LABELS), t["total"], bold)):
        c.setFont(f, 10)
        c.drawString(330, y, label)
        c.drawRightString(w - 40, y, pre + fmt(v, euro) + post)
        y -= 15
    c.setFont(reg, 8)
    c.drawString(40, 50, "Thank you for your business. Payment within 30 days.")
    c.save()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="holdout")
    ap.add_argument("--count", type=int, default=120)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for i in range(a.count):
        t = truth(rng, i)
        draw(t, out / f"{t['id']}.pdf", rng)
        (out / f"{t['id']}.truth.json").write_text(json.dumps(t, indent=1))
    print(f"wrote {a.count} held-out invoices to {out}")
