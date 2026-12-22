"""Seeded random invoice/receipt generator with ground truth (written by PDFCog's QA, not tuned on the engine).
gen(seed) -> (pdf_path, truth dict). Truth amounts are the PRINTED values (with injected errors)."""
import random, json, math, os
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.pdfbase.pdfmetrics import stringWidth

OUT = os.environ.get("QAFZ_OUT", os.path.join(os.environ.get("TMPDIR", "/tmp"), "pdfcog-fuzz", "out"))
os.makedirs(OUT, exist_ok=True)

WORDS = ("consulting design review annual support licence license hosting server migration audit report widget bracket steel "
         "bolt washer cable printer toner paper ream box module training workshop onsite travel setup maintenance repair "
         "labour labor parts filter valve pump sensor display monitor keyboard adapter battery charger subscription premium "
         "standard basic deluxe service fee development testing deployment integration analysis strategy branding logo "
         "photography editing translation copywriting cleaning delivery installation calibration inspection").split()

def r2(x): return round(x + 1e-9, 2)

def group(intpart, style):
    s = str(intpart)
    if style == "in":
        if len(s) <= 3: return s
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2: parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        return ",".join(parts) + "," + tail
    sep = {"us": ",", "eu": ".", "plain": "", "ch": "'", "fr": " "}[style]
    out = []
    while len(s) > 3: out.insert(0, s[-3:]); s = s[:-3]
    out.insert(0, s)
    return sep.join(out)

def fmt_num(x, style, dec=2):
    neg = x < 0; x = abs(x)
    q = f"{x:.{dec}f}"
    ip, fp = (q.split(".") + [""])[:2]
    dp = "," if style in ("eu", "fr") else "."
    s = group(int(ip), style) + (dp + fp if dec else "")
    return ("-" if neg else "") + s

class Money:
    def __init__(self, rnd, region):
        self.style = {"us": "us", "eu": "eu", "in": "in", "uk": "us", "ch": "ch", "fr": "fr", "plain": "plain"}[region]
        cur = {"us": ["$", "USD", ""], "uk": ["£", "GBP", ""], "eu": ["€", "EUR", ""], "fr": ["€", "EUR"], "in": ["Rs.", "INR", ""],
               "ch": ["CHF"], "plain": ["", "USD", "$"]}[region]
        self.cur = rnd.choice(cur)
        self.pos = "after" if (self.cur in ("€", "EUR") and rnd.random() < 0.6) or (self.cur in ("USD", "GBP", "INR", "CHF") and rnd.random() < 0.3) else "before"
        self.cells_cur = self.cur and rnd.random() < 0.3
        self.neg = rnd.choice(["minus", "minus", "paren", "minus_after_sign"])
    def f(self, x, cur=True, dec=2):
        body = fmt_num(abs(x), self.style, dec)
        c = self.cur if cur else ""
        sp = " " if len(c) > 1 or random.random() < 0.0 else ""
        if c:
            s = f"{c}{sp}{body}" if self.pos == "before" else f"{body} {c}"
        else:
            s = body
        if x < 0:
            if self.neg == "paren": s = f"({s})"
            elif self.neg == "minus_after_sign" and c and self.pos == "before": s = f"{c}{sp}-{body}"
            else: s = "-" + s
        return s
    def cell(self, x): return self.f(x, cur=self.cells_cur)

def fmt_qty(q, style):
    if float(q).is_integer(): return str(int(q))
    s = f"{q:g}"
    return s.replace(".", ",") if style in ("eu", "fr") else s

def fmt_date(rnd, d, region):
    import datetime
    mon = d.strftime("%B"); mo3 = d.strftime("%b")
    opts = [f"{mon} {d.day}, {d.year}", f"{d.day} {mo3} {d.year}", f"{d.day} {mon} {d.year}", d.isoformat(), f"{mo3} {d.day}, {d.year}"]
    if region in ("us", "plain"): opts += [f"{d.month:02d}/{d.day:02d}/{d.year}"] * 2
    if region in ("uk", "in"): opts += [f"{d.day:02d}/{d.month:02d}/{d.year}"] * 2
    if region in ("eu", "fr", "ch"): opts += [f"{d.day:02d}.{d.month:02d}.{d.year}"] * 3
    return rnd.choice(opts)

FONTS = [("Helvetica", "Helvetica-Bold"), ("Times-Roman", "Times-Bold"), ("Courier", "Courier-Bold")]

def gen(seed, npages=None):
    p, t = _gen(seed, None)
    if t["pages"] > 1:
        p, t = _gen(seed, t["pages"])
    return p, t

def _gen(seed, npages):
    rnd = random.Random(seed)
    random.seed(seed)
    import datetime
    family = rnd.choices(["standard", "extracols", "noprice", "eu", "india", "multipage", "sections", "charges", "receipt", "misleading"],
                         weights=[14, 14, 8, 10, 8, 10, 8, 10, 10, 8])[0]
    region = {"eu": rnd.choice(["eu", "fr", "ch"]), "india": "in"}.get(family, rnd.choice(["us", "us", "uk", "plain", "eu", "in"]) if family != "receipt" else rnd.choice(["us", "uk", "plain", "eu"]))
    M = Money(rnd, region)
    T = {"seed": seed, "family": family, "region": region, "template": "receipt" if family == "receipt" else "invoice", "error": None, "notes": []}
    font, bold = rnd.choice(FONTS)
    if family == "receipt":
        return gen_receipt(rnd, seed, T, M, font, bold)
    fs = rnd.choice([7.5, 8, 9, 9, 10, 10.5])
    # ---- columns
    has_price = family != "noprice"
    qty_lab = rnd.choice(["Qty", "Qty.", "Quantity", "Units", "Hrs", "Hours", "QTY", "Menge", "Cantidad", "Pcs"])
    price_lab = rnd.choice(["Rate", "Price", "Unit Price", "Each", "Unit cost", "Unit Price", "Price/Unit", "Preis", "Precio", "MRP"])
    amt_lab = rnd.choice(["Amount", "Total", "Line total", "Net", "Amount", "Betrag", "Line Total", "Value", "Net amount", "Ext. Price"])
    desc_lab = rnd.choice(["Description", "Item", "Description", "Product", "Service", "Item description", "Particulars", "Details", "Article"])
    if region == "in" or family == "india":
        amt_lab = rnd.choice(["Amount", "Taxable Value", "Amount", amt_lab])
    has_qty = not (family == "noprice" and rnd.random() < 0.5)
    extras = []
    if family in ("extracols", "india") or rnd.random() < 0.2:
        pool = ["S.No.", "SKU", "HSN", "Unit", "Weight", "Date", "Year", "Disc %", "Discount", "Tax %", "VAT amount", "Item No.", "#"]
        if family == "india": pool = ["S.No.", "HSN", "HSN/SAC", "Unit", "GST %", "Tax %", "Disc %"] 
        extras = rnd.sample(pool, rnd.choice([1, 1, 2, 2, 3]))
        seen, ded = set(), []
        for e in extras:
            k = {"#": "S.No.", "HSN/SAC": "HSN", "GST %": "Tax %"}.get(e, e)
            if k not in seen: seen.add(k); ded.append(e)
        extras = ded
    T["extras"] = extras
    # ---- items
    n = rnd.choice([1, 2, 3, 4, 5, 6, 8, 10, 12]) if family != "multipage" else rnd.randint(28, 70)
    hours = qty_lab in ("Hrs", "Hours")
    items = []
    base_date = datetime.date(2026, rnd.randint(1, 12), rnd.randint(1, 28))
    sections = family == "sections"
    for i in range(n):
        nd = rnd.choice([1, 2, 2, 3, 4, 6, 9]) if rnd.random() < 0.85 else rnd.randint(10, 22)
        desc = " ".join(rnd.choice(WORDS) for _ in range(nd)).capitalize()
        if rnd.random() < 0.15: desc += f" ({rnd.randint(2, 500)} pcs)"
        if rnd.random() < 0.1: desc = f"Phase {rnd.randint(1,4)} - " + desc
        q = rnd.choice([1, 1, 2, 3, 4, 5, 10, 12, 24, 100, 250]) if not hours else rnd.choice([0.5, 1, 1.5, 2, 2.25, 7.5, 8, 12, 40])
        if rnd.random() < 0.05: q = rnd.choice([0.5, 1.5, 2.5])
        p = r2(rnd.choice([rnd.uniform(0.5, 30), rnd.uniform(10, 300), rnd.uniform(100, 5000)]))
        if rnd.random() < 0.15: p = float(rnd.choice([5, 10, 25, 50, 75, 100, 150, 1200]))
        if p > 500 and q > 10: q = rnd.choice([1, 2, 3])
        amt = r2(q * p)
        it = {"description": desc, "quantity": q if has_qty else None, "unitPrice": p if has_price and has_qty else None, "amount": amt}
        disc_pct = rnd.choice([0, 0, 5, 10]) if any(e in extras for e in ("Disc %", "Discount")) else 0
        if disc_pct:
            it["_disc"] = r2(amt * disc_pct / 100); it["_discpct"] = disc_pct; it["amount"] = r2(amt - it["_disc"])
        else:
            it["_disc"], it["_discpct"] = 0.0, 0
        it["_taxpct"] = rnd.choice([5, 12, 18]) if region == "in" else rnd.choice([0, 7, 19, 20])
        it["_vat"] = r2(it["amount"] * it["_taxpct"] / 100)
        it["_sku"] = rnd.choice([f"{rnd.choice('ABCDXZ')}{rnd.choice('ABKPQ')}-{rnd.randint(100,99999)}", str(rnd.randint(1000, 999999))])
        it["_hsn"] = str(rnd.choice([8471, 8473, 998314, 84713010, 3926, 4820]))
        it["_unit"] = rnd.choice(["pcs", "hrs", "kg", "ea", "box", "m"])
        it["_weight"] = f"{rnd.uniform(0.1, 50):.1f} kg"
        it["_date"] = (base_date + datetime.timedelta(days=i)).strftime(rnd.choice(["%Y-%m-%d", "%m/%d/%Y", "%d.%m.%Y"])) if True else ""
        it["_year"] = str(rnd.choice([2024, 2025, 2026]))
        items.append(it)
    # negative / discount rows
    if family in ("charges", "standard", "misleading") and rnd.random() < 0.3 and n >= 2:
        d = -r2(rnd.choice([5, 10, 25, 50]) + rnd.choice([0, 0.5, 0.99]))
        lab = rnd.choice(["Discount", "Promo discount", "Credit note applied", "Loyalty rebate", "Returned item"])
        it = {"description": lab, "quantity": (1 if has_qty and rnd.random() < 0.5 else None), "unitPrice": None, "amount": d,
              "_disc": 0.0, "_discpct": 0, "_taxpct": 0, "_vat": 0.0, "_sku": "", "_hsn": "", "_unit": "", "_weight": "", "_date": "", "_year": ""}
        if it["quantity"] is not None and has_price: it["unitPrice"] = d
        items.append(it)
    # ---- sections
    sec_heads = {}
    sec_sub_rows = {}
    if sections:
        k = rnd.choice([2, 3])
        cuts = sorted(rnd.sample(range(1, len(items)), min(k - 1, max(0, len(items) - 1)))) if len(items) > 1 else []
        starts = [0] + cuts
        for si, s0 in enumerate(starts):
            sec_heads[s0] = rnd.choice(["Hardware", "Services", "Software", "Phase " + str(si + 1), "Materials", "Labour", "Section " + "ABC"[si] + ":"])
        if rnd.random() < 0.5:  # section subtotal rows inside the table
            ends = cuts + [len(items)]
            lab = rnd.choice(["Section total", "Subtotal", "Group total", "Total " + "", "Sum"])
            for si, e in enumerate(ends):
                s0 = starts[si]
                sec_sub_rows[e - 1] = (lab, r2(sum(it["amount"] for it in items[s0:e])))
            T["notes"].append("section_subtotal_rows:" + lab)
    # ---- totals
    sub = r2(sum(it["amount"] for it in items))
    tax_kind = rnd.choice(["single", "single", "single", "none", "exempt", "cgst_sgst", "igst", "hst_pst", "incl"]) if family != "india" else rnd.choice(["cgst_sgst", "igst", "cgst_sgst"])
    if region in ("eu", "fr", "ch") and tax_kind in ("cgst_sgst", "igst", "hst_pst"): tax_kind = "single"
    charges = []
    if family == "charges" or rnd.random() < 0.15:
        if rnd.random() < 0.6: charges.append(("shipping", rnd.choice(["Shipping", "Shipping & handling", "Freight", "Delivery", "Postage"]), r2(rnd.choice([4.99, 9.95, 15, 25, 49.5]))))
        if rnd.random() < 0.5: charges.append(("discount", rnd.choice(["Discount", "Discount (10%)", "Early payment discount", "Rebate"]), -r2(sub * rnd.choice([0.05, 0.1]))))
        if rnd.random() < 0.3: charges.append(("fee", rnd.choice(["Handling fee", "Service charge", "Card surcharge", "Environmental fee"]), r2(rnd.choice([2.5, 3, 12]))))
    taxable = r2(sub + sum(c[2] for c in charges))
    tax_lines = []
    rate = rnd.choice([5, 6, 7, 8.25, 10, 13, 19, 20, 21, 7.7, 8.875])
    vatword = {"eu": rnd.choice(["VAT", "MwSt", "IVA", "TVA", "USt"]), "fr": "TVA", "ch": rnd.choice(["MwSt", "VAT"])}.get(region, rnd.choice(["Tax", "Sales tax", "VAT", "GST"]))
    if tax_kind == "single": tax_lines = [(f"{vatword} {fmt_num(rate, M.style, 0 if float(rate).is_integer() else 2 if rate != 8.875 else 3)}%" if rnd.random() < 0.7 else vatword, r2(taxable * rate / 100))]
    elif tax_kind == "exempt": tax_lines = [(rnd.choice(["Tax (exempt)", "VAT 0%", "Sales tax 0%", "Tax"]), 0.0)]
    elif tax_kind == "cgst_sgst":
        rr = rnd.choice([2.5, 6, 9]); tax_lines = [(f"CGST @ {rr:g}%", r2(taxable * rr / 100)), (f"SGST @ {rr:g}%", r2(taxable * rr / 100))]
    elif tax_kind == "igst":
        rr = rnd.choice([5, 12, 18]); tax_lines = [(f"IGST {rr}%", r2(taxable * rr / 100))]
    elif tax_kind == "hst_pst":
        if rnd.random() < 0.5: tax_lines = [("HST 13%", r2(taxable * 0.13))]
        else: tax_lines = [("GST 5%", r2(taxable * 0.05)), ("PST 7%", r2(taxable * 0.07))]
    tax_total = r2(sum(t[1] for t in tax_lines))
    total = r2(taxable + tax_total)
    incl_amt = None
    if tax_kind == "incl":
        incl_amt = r2(sub - sub / (1 + rate / 100))
        total = taxable; tax_total = incl_amt
    # misleading extras
    paid = prev = None
    if family == "misleading":
        m = rnd.choice(["paid_partial", "paid_full", "prev_balance", "excl_label", "balance_first"])
        T["notes"].append("mislead:" + m)
        if m in ("paid_partial", "paid_full"): paid = total if m == "paid_full" else r2(total * rnd.choice([0.3, 0.5]))
        if m == "prev_balance": prev = r2(rnd.uniform(50, 900))
        T["mislead"] = m
    else:
        T["mislead"] = None
    # ---- error injection
    shown_items = [dict(it) for it in items]
    shown_sub, shown_total = sub, total
    err = None
    if rnd.random() < 0.28:
        kinds = ["sub", "total"] + (["row", "qty"] if has_price and has_qty else [])
        err = {"kind": rnd.choice(kinds), "size": rnd.choice(["tiny", "small", "medium", "large", "swap"])}
        def delta(v):
            v = abs(v) or 1
            s = err["size"]
            if s == "tiny": return rnd.choice([0.02, 0.05, 0.1, 1.0])
            if s == "small": return r2(max(0.02, v * rnd.uniform(0.001, 0.0045)))
            if s == "medium": return r2(max(0.5, v * rnd.uniform(0.01, 0.05)))
            if s == "large": return r2(max(5, v * rnd.uniform(0.1, 0.5)))
            return None
        def swap(v):
            s = f"{abs(v):.2f}"; ds = [i for i, ch in enumerate(s) if ch.isdigit()]
            for _ in range(20):
                i = rnd.choice(ds[:-1]); j = ds[ds.index(i) + 1]
                t = list(s); t[i], t[j] = t[j], t[i]; t = "".join(t)
                if t != s and not t.startswith("0"): return float(t) - abs(v)
            return 9.0
        dv = lambda v: (swap(v) if err["size"] == "swap" else delta(v) * rnd.choice([1, -1]))
        k = err["kind"]
        if k == "row":
            cand = [i for i, it in enumerate(shown_items) if it["unitPrice"] is not None and it["amount"] > 0 and not it["_disc"]]
            if not cand: err = None
            else:
                i = rnd.choice(cand); d = r2(dv(shown_items[i]["amount"]))
                if shown_items[i]["amount"] + d <= 0: d = abs(d)
                shown_items[i]["amount"] = r2(shown_items[i]["amount"] + d); err["row"] = i; err["delta"] = d
                shown_sub = r2(sum(it["amount"] for it in shown_items)); shown_total = r2(shown_total + d)  # consistent totals
                if tax_kind == "incl": shown_total = r2(shown_sub + sum(c[2] for c in charges))
        elif k == "qty":
            cand = [i for i, it in enumerate(shown_items) if it["unitPrice"] is not None and it["quantity"] is not None and it["amount"] > 0 and not it["_disc"]]
            if not cand: err = None
            else:
                i = rnd.choice(cand); q = shown_items[i]["quantity"]
                nq = rnd.choice([q + 1, q * 10, max(1, q - 1) if q > 1 else 2, q + 0.5 if not float(q).is_integer() else q + 2])
                if nq == q: nq = q + 1
                shown_items[i]["quantity"] = nq; err["row"] = i; err["newq"] = nq; err["size"] = "qty"
        elif k == "sub":
            d = r2(dv(sub)); shown_sub = r2(sub + d); shown_total = r2(total + d); err["delta"] = d
        elif k == "total":
            d = r2(dv(total)); shown_total = r2(total + d); err["delta"] = d
        if err is not None and err.get("delta", 1) == 0: err = None
    T["error"] = err
    # ---- truth
    T["items"] = [{k: v for k, v in it.items() if not k.startswith("_")} for it in shown_items]
    T["subtotal"] = shown_sub
    T["tax"] = tax_total
    T["total"] = shown_total
    T["tax_kind"] = tax_kind
    T["charges"] = charges
    # ---- header data
    inv = rnd.choice([f"INV-{rnd.randint(2024,2026)}-{rnd.randint(1,9999):04d}", str(rnd.randint(1000, 999999)), f"A/{rnd.randint(2024,2026)}/{rnd.randint(1,999)}",
                      f"{rnd.randint(2024,2026)}-{rnd.randint(1,99999):05d}", f"INV{rnd.randint(1,99999):05d}", f"F{rnd.randint(100,9999)}"])
    inv_lab = rnd.choice(["Invoice No.:", "Invoice #", "Invoice Number:", "Invoice #:", "Invoice No", "Bill No.:", "Document No.:", "Inv. No.", "Invoice:", "Tax Invoice No."])
    if region == "in": inv_lab = rnd.choice(["Invoice No.:", "Bill No.:", "Tax Invoice No.", "Invoice No:"])
    d = datetime.date(rnd.randint(2024, 2026), rnd.randint(1, 12), rnd.randint(1, 28))
    due = d + datetime.timedelta(days=rnd.choice([14, 30, 45]))
    date_lab = rnd.choice(["Invoice Date:", "Date:", "Issue date:", "Date of issue:", "Dated:", "Invoice date"])
    T["invoiceNumber"] = inv; T["invoiceDate"] = d.isoformat()
    ds, dues = fmt_date(rnd, d, region), None
    dues = fmt_date(rnd, due, region)
    due_first = rnd.random() < 0.08
    T["notes"].append("due_first" if due_first else "")
    # ---- render
    pagesize = rnd.choice([letter, A4])
    W, H = pagesize
    path = os.path.join(OUT, f"d{seed:05d}.pdf")
    c = canvas.Canvas(path, pagesize=pagesize)
    margin = rnd.choice([36, 48, 60])
    right_align_nums = rnd.random() < 0.8
    ruled = rnd.choice(["none", "none", "hlines", "grid", "header_band"])
    lh = fs * rnd.choice([1.3, 1.45, 1.6])
    # columns spec
    cols = [("desc", desc_lab)]
    if has_qty: cols.append(("qty", qty_lab))
    if has_price and has_qty: cols.append(("price", price_lab))
    cols.append(("amt", amt_lab))
    for e in extras:
        key = {"S.No.": "sno", "#": "sno", "Item No.": "itemno", "SKU": "sku", "HSN": "hsn", "HSN/SAC": "hsn", "Unit": "unit", "Weight": "weight", "Date": "date", "Year": "year",
               "Disc %": "discpct", "Discount": "disc", "Tax %": "taxpct", "GST %": "taxpct", "VAT amount": "vat"}[e]
        if key in ("sno", "itemno", "sku", "hsn", "date"): pos = rnd.choice([0, 0, 1])
        elif key in ("unit",): pos = next(i for i, cc in enumerate(cols) if cc[0] in ("qty", "amt")) + 1 if has_qty else len(cols) - 1
        else: pos = len(cols) - 1 if rnd.random() < 0.6 else len(cols)
        cols.insert(min(pos, len(cols)), (key, e))
    if rnd.random() < 0.15 and has_qty and has_price:  # column order shuffle: price before qty
        qi = [k for k, _ in cols].index("qty"); pi = [k for k, _ in cols].index("price"); cols[qi], cols[pi] = cols[pi], cols[qi]
    def cellval(key, i, it):
        if key == "desc": return it["description"]
        if key == "qty": return "" if it["quantity"] is None else fmt_qty(it["quantity"], M.style)
        if key == "price": return "" if it["unitPrice"] is None else M.cell(it["unitPrice"])
        if key == "amt": return M.cell(it["amount"])
        if key == "sno": return str(i + 1) if it["_sku"] != "" or True else ""
        if key == "itemno": return str(100 + i * 10)
        if key == "sku": return it["_sku"]
        if key == "hsn": return it["_hsn"]
        if key == "unit": return it["_unit"]
        if key == "weight": return it["_weight"]
        if key == "date": return it["_date"]
        if key == "year": return it["_year"]
        if key == "discpct": return f"{it['_discpct']}%" if it["_discpct"] else ("0%" if rnd.random() < 0.5 else "")
        if key == "disc": return fmt_num(it["_disc"], M.style) if it["_disc"] else rnd.choice(["", "0.00" if M.style != "eu" else "0,00", "-"])
        if key == "taxpct": return f"{it['_taxpct']}%"
        if key == "vat": return fmt_num(it["_vat"], M.style)
        return ""
    # widths
    sw = lambda s, f=font: stringWidth(s, f, fs)
    avail = W - 2 * margin
    pad = rnd.choice([8, 12, 18])
    widths = {}
    for key, lab in cols:
        if key == "desc": continue
        vals = [cellval(key, i, it) for i, it in enumerate(shown_items)]
        widths[key] = max([sw(lab, bold)] + [sw(v) for v in vals]) + pad
    descw = avail - sum(widths.values())
    if descw < 90:
        T["notes"].append("too_wide"); descw = 90
    descw = min(descw, max(sw(it["description"]) for it in shown_items) + pad + rnd.choice([0, 40, 120])) if rnd.random() < 0.5 else descw
    widths["desc"] = descw
    xs = {}; x = margin
    for key, lab in cols:
        xs[key] = (x, x + widths[key]); x += widths[key]
    numeric_keys = {"qty", "price", "amt", "disc", "vat", "weight", "taxpct", "discpct"}
    def draw_cell(key, text, y, fnt=font):
        x0, x1 = xs[key]
        c.setFont(fnt, fs)
        if key in numeric_keys and right_align_nums: c.drawRightString(x1 - pad / 2, y, text)
        elif key in numeric_keys and rnd.random() < 0: c.drawCentredString((x0 + x1) / 2, y, text)
        else: c.drawString(x0 + (pad / 2 if key != "desc" else 2), y, text)
    def wrap(text, w):
        out, line = [], ""
        for wd in text.split():
            t = (line + " " + wd).strip()
            if sw(t) <= w - 4 or not line: line = t
            else: out.append(line); line = wd
        out.append(line); return out
    page_no = [1]
    total_pages_est = 1
    footer_kind = rnd.choice(["pageof", "page", "cont", "none"])
    COMPANY = rnd.choice(["Acme Supplies Ltd", "Northwind Traders", "Blue Fern Studio", "Sharma Electricals Pvt Ltd", "Müller GmbH", "Quick Print Co.", "Orbit Consulting LLC", "Café Lumière"])
    def header_block(first):
        y = H - margin
        c.setFont(bold, fs + 6)
        company = COMPANY
        title = rnd.choice(["INVOICE", "Invoice", "TAX INVOICE", "Tax Invoice", "Rechnung / Invoice", "Facture / Invoice", "Commercial Invoice"])
        if first:
            c.drawString(margin, y, company); 
            c.setFont(bold, fs + 8); c.drawRightString(W - margin, y, title)
            y -= lh * 1.6
            c.setFont(font, fs)
            for ln in [rnd.choice(["12 High Street", "4410 Market Ave, Suite 200", "Plot 22, MIDC", "Hauptstr. 5"]), rnd.choice(["London EC1A 1BB", "Springfield, IL 62704", "Pune 411001", "10115 Berlin"]),
                       rnd.choice(["VAT Reg No. GB123456789", "GSTIN: 27AAPFU0939F1ZV", "Tax ID: 94-1234567", "USt-IdNr. DE123456789", "Phone: +1 555 0100"])]:
                c.drawString(margin, y, ln); y -= lh
            # meta block
            meta = [(inv_lab, inv), (date_lab, ds), ("Due Date:", dues)]
            if due_first: meta = [meta[2], meta[0], meta[1]]
            if rnd.random() < 0.3: meta.append(("PO Number:", f"PO-{rnd.randint(100,9999)}"))
            my = H - margin - lh * 1.6
            mx = W - margin - rnd.choice([170, 200, 230])
            layout = rnd.choice(["right_pairs", "right_pairs", "inline"])
            for lab, val in meta:
                if layout == "inline":
                    c.drawString(mx, my, f"{lab} {val}")
                else:
                    c.drawString(mx, my, lab); c.drawRightString(W - margin, my, val)
                my -= lh
            y = min(y, my) - lh
            c.setFont(bold, fs); c.drawString(margin, y, rnd.choice(["Bill To:", "Bill To", "Billed to:", "Customer:"])); y -= lh
            c.setFont(font, fs)
            for ln in [rnd.choice(["Jane Doe", "Globex Corporation", "R. K. Enterprises", "Stark Industries"]), rnd.choice(["77 Elm Road", "1 Infinite Loop", "MG Road"]), rnd.choice(["Boston, MA 02110", "Mumbai 400001", "Paris 75008"])]:
                c.drawString(margin, y, ln); y -= lh
            if rnd.random() < 0.2:
                c.drawString(margin, y, rnd.choice(["Payment terms: Net 30", "Project: website refresh 2026", "Reference: order 5521 placed 3 items"])); y -= lh
            y -= lh
        else:
            c.setFont(font, fs); c.drawString(margin, y, f"{company} - {inv_lab} {inv} (continued)"); y -= lh * 2
        return y
    def table_header(y):
        if ruled == "header_band":
            c.setFillGray(0.88); c.rect(margin, y - fs * 0.35, xs[cols[-1][0]][1] - margin, lh, stroke=0, fill=1); c.setFillGray(0)
        for key, lab in cols: draw_cell(key, lab, y, bold)
        if ruled in ("hlines", "grid", "header_band"):
            c.line(margin, y - fs * 0.45, xs[cols[-1][0]][1], y - fs * 0.45)
        if ruled == "grid": c.line(margin, y + lh - fs * 0.35, xs[cols[-1][0]][1], y + lh - fs * 0.35)
        return y - lh
    def footer():
        c.setFont(font, fs - 1)
        t = {"pageof": f"Page {page_no[0]} of {npages or 1}", "page": f"Page {page_no[0]}", "cont": "Continued on next page", "none": ""}[footer_kind]
        return t
    footers = []
    y = header_block(True)
    ytop_table = y
    y = table_header(y)
    grid_top = y + lh
    bottom_limit = margin + lh * 3
    totals_need = lh * (6 + len(tax_lines) + len(charges))
    for i, it in enumerate(shown_items):
        if i in sec_heads:
            c.setFont(bold, fs); c.drawString(xs["desc"][0] + 2, y, sec_heads[i]); y -= lh
        dl = wrap(it["description"], widths["desc"])
        need = lh * len(dl)
        if y - need < bottom_limit:
            if ruled == "grid":
                for key, _ in cols: c.line(xs[key][0], grid_top + 0, xs[key][0], y + lh - fs * 0.35)
                c.line(xs[cols[-1][0]][1], grid_top, xs[cols[-1][0]][1], y + lh - fs * 0.35)
            ft = footer()
            if ft: footers.append((page_no[0], ft))
            c.setFont(font, fs - 1); c.drawCentredString(W / 2, margin / 2, ft.replace("{N}", "?")) if False else None
            if ft: c.drawCentredString(W / 2, margin * 0.6, ft)
            c.showPage(); page_no[0] += 1
            y = header_block(False)
            y = table_header(y) if rnd.random() < 0.9 or True else y
            grid_top = y + lh
        for key, lab in cols:
            v = cellval(key, i, it)
            if key == "desc":
                for k2, ln in enumerate(dl): draw_cell("desc", ln, y - k2 * lh)
            elif v != "":
                draw_cell(key, v, y)
        y -= need
        if ruled in ("hlines", "grid"): c.setLineWidth(0.3); c.line(margin, y + lh - fs * 0.35, xs[cols[-1][0]][1], y + lh - fs * 0.35); c.setLineWidth(1)
        if i in sec_sub_rows:
            lab, v = sec_sub_rows[i]
            c.setFont(bold, fs); c.drawString(xs["desc"][0] + 2, y, lab); draw_cell("amt", M.cell(v), y, bold); y -= lh
    if ruled == "grid":
        for key, _ in cols: c.line(xs[key][0], grid_top, xs[key][0], y + lh - fs * 0.35)
        c.line(xs[cols[-1][0]][1], grid_top, xs[cols[-1][0]][1], y + lh - fs * 0.35)
    if y - totals_need < margin:
        ft = footer()
        if ft: c.setFont(font, fs - 1); c.drawCentredString(W / 2, margin * 0.6, ft)
        c.showPage(); page_no[0] += 1; y = header_block(False)
    y -= lh * 0.5
    # totals block
    tl = []
    sub_lab = rnd.choice(["Subtotal", "Subtotal:", "Sub-total", "SUBTOTAL", "Sub Total", "Net total", "Total excl. VAT" if vatword in ("VAT", "MwSt", "TVA", "IVA", "USt") else "Subtotal", "Total before tax"])
    if region == "in": sub_lab = rnd.choice(["Taxable Amount", "Sub Total", "Subtotal", "Total Taxable Value"])
    show_sub = rnd.random() < 0.88 or err and err["kind"] == "sub"
    if T["mislead"] == "prev_balance": tl.append(("Previous balance", prev))
    if show_sub: tl.append((sub_lab, shown_sub))
    else: T["notes"].append("no_subtotal_line")
    T["subtotal_printed"] = bool(show_sub)
    for _, lab, v in charges: tl.append((lab, v))
    if tax_kind == "incl":
        pass
    else:
        for lab, v in tax_lines: tl.append((lab, v))
    tot_lab = rnd.choice(["Total", "TOTAL", "Grand Total", "Total Due", "Amount Due", "Invoice Total", "Total:", "Total amount"])
    if vatword in ("VAT", "MwSt", "TVA") and tax_kind in ("single", "incl") and rnd.random() < 0.3: tot_lab = "Total incl. " + vatword
    if T["mislead"] == "balance_first":
        tot_lab = "Total"
    tl.append((tot_lab, shown_total))
    if tax_kind == "incl":
        tl.append((rnd.choice([f"Includes {vatword} {rate:g}%", f"incl. {rate:g}% {vatword}", f"{vatword} included ({rate:g}%)"]), incl_amt))
    if T["mislead"] in ("paid_partial", "paid_full"):
        tl.append((rnd.choice(["Amount paid", "Paid", "Payment received", "Less: deposit"]), -paid if rnd.random() < 0.5 else paid))
        tl.append((rnd.choice(["Balance due", "Balance Due", "Amount outstanding"]), r2(shown_total - paid)))
    if T["mislead"] == "prev_balance":
        tl.append(("Balance due", r2(shown_total + prev)))
    lx = W - margin - rnd.choice([180, 220, 260])
    for lab, v in tl:
        c.setFont(bold if "otal" in lab or "Due" in lab or "due" in lab else font, fs)
        c.drawString(lx, y, lab)
        c.drawRightString(W - margin - (0 if rnd.random() < 0.7 else 4), y, M.f(v))
        y -= lh
    if T["mislead"] == "balance_first":
        # summary box at top-left under bill-to? put it near bottom notes instead: "Amount due 30 days ..."
        c.setFont(font, fs); c.drawString(margin, y - lh, f"Please pay {M.f(shown_total)} by {dues}. Late fee 1.5% per month."); y -= 2 * lh
    if rnd.random() < 0.4:
        c.setFont(font, fs - 1)
        for ln in rnd.sample(["Thank you for your business!", "Bank: IBAN DE89 3704 0044 0532 0130 00", "Payment due within 30 days.", "Tax ID: 12-3456789",
                              "All prices in " + (M.cur or "local currency") + ".", "Questions? billing@example.com"], 2):
            y -= lh; c.drawString(margin, y, ln)
    ft = footer() if page_no[0] > 1 else ""
    if ft: c.setFont(font, fs - 1); c.drawCentredString(W / 2, margin * 0.6, ft.replace("Continued on next page", ""))
    c.showPage(); c.save()
    T["pages"] = page_no[0]
    return path, T

def gen_receipt(rnd, seed, T, M, font, bold):
    import datetime
    W = rnd.choice([164, 204, 226]); fs = rnd.choice([6.5, 7, 8])
    n = rnd.randint(1, 12)
    names = ["Latte", "Cappuccino", "Bagel", "Croissant", "Water 500ml", "Sandwich turkey club", "Salad bowl", "Muffin blueberry", "Tea", "Cookie", "Chips", "Soda can", "Bananas 1kg", "Milk 2L", "Bread loaf whole wheat"]
    items = []
    for i in range(n):
        q = rnd.choice([1, 1, 1, 2, 3])
        p = r2(rnd.choice([rnd.uniform(0.5, 9), float(rnd.choice([1, 2, 3.5, 4.25]))]))
        items.append({"description": rnd.choice(names), "quantity": q, "unitPrice": p, "amount": r2(q * p)})
    style = rnd.choice(["hdr_4col", "hdr_2col", "nohdr_qx", "nohdr_2col", "hdr_3col"])
    T["receipt_style"] = style
    if style in ("hdr_2col", "nohdr_2col", "nohdr_qx"):
        for it in items:
            if style != "nohdr_qx": it["quantity"] = None if it["quantity"] == 1 else it["quantity"]
    if style in ("hdr_2col", "nohdr_2col"):
        for it in items:
            if it["quantity"] is not None: it["description"] = f"{it['quantity']} x {it['description']}"
            it["quantity"] = None; it["unitPrice"] = None
    if style == "hdr_3col":
        for it in items: it["unitPrice"] = None
    sub = r2(sum(it["amount"] for it in items))
    rate = rnd.choice([0, 5, 7.25, 8.875, 10, 20])
    tax = r2(sub * rate / 100); total = r2(sub + tax)
    err = None
    shown = [dict(it) for it in items]; shown_sub, shown_total = sub, total
    if rnd.random() < 0.28:
        k = rnd.choice(["sub", "total"] + (["row"] if style in ("hdr_4col", "nohdr_qx") else []))
        d = r2(rnd.choice([0.05, 0.1, 1.0, 0.01 * max(5, int(sub * 0.3)), 2.0]) * rnd.choice([1, -1]))
        err = {"kind": k, "delta": d}
        if k == "row":
            i = rnd.randrange(n); shown[i]["amount"] = r2(shown[i]["amount"] + d); shown_sub = r2(sub + d); shown_total = r2(total + d)
            if shown[i]["amount"] <= 0: shown[i]["amount"] = r2(shown[i]["amount"] - 2 * d); shown_sub = r2(sub - d); shown_total = r2(total - d); err["delta"] = -d
        elif k == "sub": shown_sub = r2(sub + d); shown_total = r2(total + d)
        else: shown_total = r2(total + d)
    T.update(error=err, items=shown, subtotal=shown_sub, tax=tax, total=shown_total, tax_kind="single", charges=[], mislead=None, extras=[])
    d = datetime.date(rnd.randint(2024, 2026), rnd.randint(1, 12), rnd.randint(1, 28))
    T["invoiceNumber"] = None; T["invoiceDate"] = d.isoformat(); T["subtotal_printed"] = True
    lines_needed = 14 + n * 2
    H = max(300, lines_needed * fs * 1.5 + 60)
    path = os.path.join(OUT, f"d{seed:05d}.pdf")
    c = canvas.Canvas(path, pagesize=(W, H))
    m = 8; y = H - 14; lh = fs * 1.4
    merchant = rnd.choice(["CORNER CAFE", "Fresh Mart", "THE BAKEHOUSE", "Joe's Diner", "City Grocers"])
    c.setFont(bold, fs + 2); c.drawCentredString(W / 2, y, merchant); y -= lh * 1.3
    c.setFont(font, fs)
    for ln in ["221 Main St", "Tel 555-0199", f"{fmt_date(rnd, d, T['region'])}  {rnd.randint(7,21):02d}:{rnd.randint(0,59):02d}", f"Receipt #: {rnd.randint(1000,99999)}", f"Cashier: {rnd.choice(['Amy','Raj','Lee'])}"]:
        c.drawCentredString(W / 2, y, ln); y -= lh
    y -= lh * 0.5
    x_amt = W - m
    hdr = {"hdr_4col": ["Item", "Qty", "Price", "Total"], "hdr_2col": ["Description", "Amount"], "hdr_3col": ["Item", "Qty", "Amount"]}.get(style)
    xq, xp = W * 0.55, W * 0.75
    if hdr:
        c.setFont(bold, fs); c.drawString(m, y, hdr[0])
        if len(hdr) == 4: c.drawRightString(xq, y, hdr[1]); c.drawRightString(xp, y, hdr[2])
        if len(hdr) == 3: c.drawRightString(xp, y, hdr[1])
        c.drawRightString(x_amt, y, hdr[-1]); y -= lh; c.setFont(font, fs)
    if rnd.random() < 0.5: c.drawString(m, y, "-" * int((W - 2 * m) / stringWidth("-", font, fs))); y -= lh
    for it in shown:
        name = it["description"]
        while stringWidth(name, font, fs) > (xq - m - 14 if style in ("hdr_4col",) else W * 0.6):
            name = name[:-1]
        it["description"] = name
        if style == "nohdr_qx":
            c.drawString(m, y, name); y -= lh
            if it["quantity"] != 1 or True:
                c.drawString(m + 8, y, f"{it['quantity']} x {M.f(it['unitPrice'], cur=False)}")
        else:
            c.drawString(m, y, name)
        if style == "hdr_4col": c.drawRightString(xq, y, str(it["quantity"])); c.drawRightString(xp, y, M.f(it["unitPrice"], cur=False))
        if style == "hdr_3col": c.drawRightString(xp, y, str(it["quantity"] or 1))
        c.drawRightString(x_amt, y, M.f(it["amount"], cur=False)); y -= lh
    if style == "hdr_3col":
        for it in shown: it["quantity"] = it["quantity"] or 1
    y -= lh * 0.5
    tl = [(rnd.choice(["SUBTOTAL", "Subtotal", "Sub-Total"]), shown_sub), (rnd.choice([f"TAX {rate:g}%", "Sales Tax", "Tax", f"VAT {rate:g}%"]), tax), (rnd.choice(["TOTAL", "Total", "AMOUNT DUE", "Grand Total"]), shown_total)]
    for lab, v in tl:
        c.drawString(m, y, lab); c.drawRightString(x_amt, y, M.f(v)); y -= lh
    pay = rnd.choice(["VISA", "MASTERCARD", "CASH", "DEBIT"])
    c.drawString(m, y, pay); c.drawRightString(x_amt, y, M.f(shown_total)); y -= lh
    if pay != "CASH": c.drawString(m, y, f"Card ************{rnd.randint(1000,9999)}"); y -= lh
    c.drawCentredString(W / 2, y - lh, "Thank you! Please come again"); c.showPage(); c.save()
    T["items"] = shown; T["pages"] = 1
    return path, T
