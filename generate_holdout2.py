#!/usr/bin/env python3
"""Second held-out set (written 2026-12-20 before the engine was run on it). Same rules as
generate_holdout.py: read the scores, never tune on single files; when used for tuning, retire it.

  python3 generate_holdout2.py --out holdout2 --count 120 --seed 23

New against both earlier sets: a SKU/code column first, quantity column before description,
two-line header labels ("Unit" over "price"), whole-number prices, Indian digit grouping
(1,23,456.00 INR), a discount line inside the table (negative amount), euro sign before the amount,
shipping as its own total line, landscape pages, Courier body with Helvetica header, notes text
under the table, and invoice numbers with letters and slashes (INV/2026/0042).
"""
import argparse, json, random
from pathlib import Path
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.pdfgen import canvas

SELLERS = ["Meridian Office Supply", "Kaveri Textiles Pvt Ltd", "Brightwater Studio", "Nordlicht Software GmbH",
           "Oakline Builders", "Saffron Event Co", "Tern & Tide Marine", "Gridline Electrical"]
# "A4 copier paper, 80 gsm (box of 5 reams)" was dropped: in Courier it printed over the price column
# (overlapping glyphs no reader can split), which made those rows unreadable rather than hard.
GOODS = ["Copier paper, box of 5 reams", "Cotton fabric roll", "Website maintenance", "Software licence, annual",
         "Timber framing", "Event staffing", "Hull cleaning", "Cable tray 3 m", "Toner cartridge", "Site survey"]
STYLES = 6


def inr(v):
    neg = v < 0; v = abs(v)
    whole, frac = f"{v:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:]); head = head[:-2]
        if head: groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + "." + frac


def fmt(v, style):
    if style == 1:
        return inr(v)
    if style == 2:
        s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return ("-" if v < 0 else "") + "€" + s
    if style == 4 and float(v).is_integer():
        return f"{v:,.0f}"
    return f"{v:,.2f}"


def truth(rng, i):
    style = i % STYLES
    items = []
    for _ in range(rng.randint(1, 9)):
        q = rng.randint(1, 50)
        p = float(rng.randint(5, 900)) if style == 4 else round(rng.uniform(0.5, 3000), 2)
        items.append({"sku": f"{rng.choice('ABCKMX')}{rng.randint(100, 999)}-{rng.randint(10, 99)}", "description": rng.choice(GOODS),
                      "quantity": q, "unit_price": p, "amount": round(q * p, 2)})
    if style == 3:
        d = round(sum(x["amount"] for x in items) * 0.1, 2)
        items.append({"sku": "DISC", "description": "Discount 10%", "quantity": 1, "unit_price": -d, "amount": -d})
    sub = round(sum(x["amount"] for x in items), 2)
    ship = round(rng.uniform(5, 60), 2) if style == 5 else 0.0
    rate = {1: 18, 2: 21}.get(style, rng.choice([0, 6, 7.5, 13]))
    tax = round((sub + ship) * rate / 100, 2)
    m, d = rng.randint(1, 12), rng.randint(1, 28)
    # currency: styles 0 and 3-5 print no currency at all, so the answer is null
    return {"id": f"h2_{i:04d}", "vendor": rng.choice(SELLERS), "invoice_number": f"INV/{rng.randint(2025, 2026)}/{rng.randint(1, 9999):04d}",
            "invoice_date": f"2026-{m:02d}-{d:02d}", "currency": {1: "INR", 2: "EUR"}.get(style), "line_items": items,
            "subtotal": sub, "shipping": ship, "tax_rate_percent": rate, "tax": tax, "total": round(sub + ship + tax, 2), "style": style}


def draw(t, path, rng):
    s = t["style"]
    size = landscape(A4) if s == 0 else rng.choice([A4, letter])
    w, h = size
    c = canvas.Canvas(str(path), pagesize=size)
    c.setFont("Helvetica-Bold", 15); c.drawString(50, h - 50, t["vendor"])
    c.setFont("Helvetica", 9); c.drawString(50, h - 64, "Registered office: 10 Sample Lane")
    y0, mo, da = t["invoice_date"].split("-")
    date = {1: f"{da}-{mo}-{y0}", 2: f"{da}.{mo}.{y0}"}.get(s, f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(mo)-1]} {int(da)}, {y0}")
    c.setFont("Helvetica", 10)
    c.drawRightString(w - 50, h - 50, f"Tax invoice {t['invoice_number']}" if s == 1 else f"Invoice no: {t['invoice_number']}")
    c.drawRightString(w - 50, h - 64, f"Dated {date}" if s == 1 else f"Date: {date}")
    if s == 1:
        c.drawRightString(w - 50, h - 78, "All amounts in INR")
    y = h - 130
    # columns: SKU | Qty | Description | Unit price | Amount  (quantity BEFORE description)
    xs = [50, 120, 165, w - 190, w - 50]
    c.setFont("Helvetica-Bold", 9)
    two_line = s in (0, 4)
    c.drawString(xs[0], y, "Code"); c.drawString(xs[1], y, "Qty"); c.drawString(xs[2], y, "Item")
    if two_line:
        c.drawRightString(xs[3], y + 10, "Unit"); c.drawRightString(xs[3], y, "price")
        c.drawRightString(xs[4], y + 10, "Line"); c.drawRightString(xs[4], y, "amount")
    else:
        c.drawRightString(xs[3], y, "Unit price"); c.drawRightString(xs[4], y, "Amount")
    c.line(50, y - 4, w - 50, y - 4)
    c.setFont("Courier", 9)
    for it in t["line_items"]:
        y -= 15
        if y < 140:
            c.showPage(); y = h - 60; c.setFont("Courier", 9)
        c.drawString(xs[0], y, it["sku"]); c.drawString(xs[1], y, str(it["quantity"]))
        c.drawString(xs[2], y, it["description"])
        c.drawRightString(xs[3], y, fmt(it["unit_price"], s)); c.drawRightString(xs[4], y, fmt(it["amount"], s))
    y -= 28
    c.setFont("Helvetica", 10)
    tax_name = {1: f"GST {t['tax_rate_percent']}%", 2: f"MwSt. {t['tax_rate_percent']}%"}.get(s, f"Tax ({t['tax_rate_percent']}%)")
    lines = [("Subtotal", t["subtotal"])]
    if s == 5:
        lines.append(("Shipping", t["shipping"]))
    lines += [(tax_name, t["tax"]), ("Total" if s != 1 else "Grand Total", t["total"])]
    for label, v in lines:
        c.drawString(w - 260, y, label); c.drawRightString(w - 50, y, fmt(v, s) + (" INR" if s == 1 and label.startswith("Grand") else "")); y -= 15
    c.setFont("Helvetica", 8)
    c.drawString(50, y - 20, "Notes: goods remain our property until paid in full. Questions? Reply to this invoice.")
    c.save()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="holdout2")
    ap.add_argument("--count", type=int, default=120)
    ap.add_argument("--seed", type=int, default=23)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for i in range(a.count):
        t = truth(rng, i)
        draw(t, out / f"{t['id']}.pdf", rng)
        (out / f"{t['id']}.truth.json").write_text(json.dumps(t, indent=1))
    print(f"wrote {a.count} invoices to {out}")
