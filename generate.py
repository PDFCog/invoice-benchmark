#!/usr/bin/env python3
"""Generate synthetic invoices with known ground truth. Same seed gives the same files.

  python3 generate.py --out data --count 200 --seed 1

Writes <id>.pdf and <id>.truth.json per invoice. Everything is invented: no real
vendor, person or customer content. Six layouts vary where labels, tables and
totals sit, so a parser must read layout and not a fixed template.
"""
import argparse, json, random
from pathlib import Path
from reportlab.lib.pagesizes import A4, letter
from reportlab.pdfgen import canvas

VENDORS = ["Northwind Supply", "Bluefin Logistics", "Kestrel Print Works", "Alder & Pike Studio",
           "Marlow Tools Ltd", "Sable Cloud Services", "Orchard Lane Foods", "Tidewater Freight"]
ITEMS = ["Consulting hours", "Cloud hosting", "Printed brochures", "Shipping", "Hardware kit",
         "Support plan", "Design work", "Packaging", "Licence renewal", "Training session"]
CURRENCY = {"USD": "$", "EUR": "EUR ", "GBP": "GBP "}
LAYOUTS = 6


def money(v):
    return f"{v:,.2f}"


def make_truth(rng, i):
    n = rng.randint(1, 8)
    lines = []
    for _ in range(n):
        qty = rng.randint(1, 20)
        price = round(rng.uniform(5, 400), 2)
        lines.append({"description": rng.choice(ITEMS), "quantity": qty, "unit_price": price,
                      "amount": round(qty * price, 2)})
    subtotal = round(sum(l["amount"] for l in lines), 2)
    rate = rng.choice([0, 5, 10, 20])
    tax = round(subtotal * rate / 100, 2)
    cur = rng.choice(list(CURRENCY))
    day = rng.randint(1, 28)
    month = rng.randint(1, 12)
    return {"id": f"inv{i:04d}", "vendor": rng.choice(VENDORS), "invoice_number": f"{rng.choice('ABCDEF')}{rng.randint(1000, 99999)}",
            "invoice_date": f"2026-{month:02d}-{day:02d}", "currency": cur, "line_items": lines,
            "subtotal": subtotal, "tax_rate_percent": rate, "tax": tax, "total": round(subtotal + tax, 2),
            "layout": i % LAYOUTS}


def draw(t, path, rng):
    size = rng.choice([A4, letter])
    c = canvas.Canvas(str(path), pagesize=size)
    w, h = size
    sym = CURRENCY[t["currency"]]
    L = t["layout"]
    label_inv = ["Invoice No", "Invoice #", "Inv. number", "Bill number", "Reference", "Document No"][L]
    label_total = ["Total", "Amount due", "Grand total", "Balance due", "Total payable", "TOTAL"][L]
    d = t["invoice_date"].split("-")
    date_txt = [f"{d[2]}/{d[1]}/{d[0]}", f"{d[1]}/{d[2]}/{d[0]}", t["invoice_date"],
                f"{d[2]}.{d[1]}.{d[0]}", f"{int(d[2])} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(d[1])-1]} {d[0]}", t["invoice_date"]][L]
    c.setFont("Helvetica-Bold", 18 if L % 2 else 14)
    c.drawString(40, h - 60, t["vendor"] if L != 3 else t["vendor"].upper())
    c.setFont("Helvetica", 10)
    x_meta = 40 if L in (0, 2, 4) else w - 240
    c.drawString(x_meta, h - 90, f"{label_inv}: {t['invoice_number']}")
    c.drawString(x_meta, h - 104, f"Date: {date_txt}")
    y = h - 170
    cols = [40, w * 0.55, w * 0.68, w * 0.82] if L < 3 else [40, w * 0.5, w * 0.64, w * 0.8]
    heads = ["Description", "Qty", "Unit price", "Amount"]
    if L == 5:
        heads = ["Item", "Quantity", "Rate", "Line total"]
    c.setFont("Helvetica-Bold", 10)
    for x, hd in zip(cols, heads):
        c.drawString(x, y, hd)
    if L in (1, 3):
        c.line(40, y - 4, w - 40, y - 4)
    c.setFont("Helvetica", 10)
    for l in t["line_items"]:
        y -= 18
        c.drawString(cols[0], y, l["description"])
        c.drawString(cols[1], y, str(l["quantity"]))
        c.drawString(cols[2], y, sym + money(l["unit_price"]))
        c.drawString(cols[3], y, sym + money(l["amount"]))
    y -= 34
    xr = w - 200
    c.drawString(xr, y, "Subtotal"); c.drawString(xr + 90, y, sym + money(t["subtotal"]))
    y -= 16
    c.drawString(xr, y, f"Tax ({t['tax_rate_percent']}%)"); c.drawString(xr + 90, y, sym + money(t["tax"]))
    y -= 20
    c.setFont("Helvetica-Bold", 11)
    c.drawString(xr, y, label_total); c.drawString(xr + 90, y, sym + money(t["total"]))
    c.save()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--count", type=int, default=60)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for i in range(a.count):
        t = make_truth(rng, i)
        draw(t, out / f"{t['id']}.pdf", rng)
        (out / f"{t['id']}.truth.json").write_text(json.dumps(t, indent=1))
    print(f"wrote {a.count} invoices to {out}")


if __name__ == "__main__":
    main()
