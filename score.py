#!/usr/bin/env python3
"""Score predictions against ground truth. Needs no API keys.

  python3 score.py --truth data --pred results/pdfcog [--name pdfcog]

A prediction is <id>.json with the same field names as <id>.truth.json (extra keys
ignored, missing keys count as wrong). Header fields are exact match after
normalising (case, spaces, number format). Line items are matched by description
and amount; we report precision, recall and F1. "Consistent" counts invoices whose
predicted line items add up to the predicted subtotal and subtotal plus tax equals
the total, so a parser that guesses cannot score well just by filling boxes.
"""
import argparse, json, re
from pathlib import Path

HEADER = ["vendor", "invoice_number", "invoice_date", "currency", "subtotal", "tax", "total"]
NUMERIC = {"subtotal", "tax", "total"}


def norm(key, v):
    if v is None:
        return None
    if key in NUMERIC:
        try:
            return round(float(str(v).replace(",", "")), 2)
        except ValueError:
            return None
    return re.sub(r"\s+", " ", str(v)).strip().lower()


def items(rec):
    out = []
    for l in rec.get("line_items") or []:
        try:
            out.append((re.sub(r"\s+", " ", str(l.get("description", ""))).strip().lower(), round(float(str(l.get("amount")).replace(",", "")), 2)))
        except (ValueError, TypeError):
            pass
    return out


def consistent(rec):
    try:
        s = sum(float(str(l["amount"]).replace(",", "")) for l in rec["line_items"])
        extra = float(rec.get("shipping") or 0)
        return abs(s - float(rec["subtotal"])) < 0.02 and abs(float(rec["subtotal"]) + extra + float(rec["tax"]) - float(rec["total"])) < 0.02
    except (KeyError, TypeError, ValueError):
        return False


def score(truth_dir, pred_dir):
    field_ok = {k: 0 for k in HEADER}
    tp = fp = fn = cons = n = missing = 0
    for tf in sorted(Path(truth_dir).glob("*.truth.json")):
        t = json.loads(tf.read_text())
        n += 1
        pf = Path(pred_dir) / f"{t['id']}.json"
        if not pf.exists():
            missing += 1
            fn += len(t["line_items"])
            continue
        p = json.loads(pf.read_text())
        for k in HEADER:
            want, got = norm(k, t.get(k)), norm(k, p.get(k))
            field_ok[k] += want == got  # null is right only when the document has no such value
        want, got = items(t), items(p)
        pool = list(want)
        for g in got:
            if g in pool:
                pool.remove(g); tp += 1
            else:
                fp += 1
        fn += len(pool)
        cons += consistent(p)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"invoices": n, "missing_predictions": missing,
            "header_accuracy": {k: round(v / n, 3) if n else 0 for k, v in field_ok.items()},
            "line_items": {"precision": round(prec, 3), "recall": round(rec, 3),
                           "f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0},
            "consistent_rate": round(cons / n, 3) if n else 0}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--truth", required=True)
    ap.add_argument("--pred", required=True)
    ap.add_argument("--name", default="")
    a = ap.parse_args()
    r = score(a.truth, a.pred)
    r["system"] = a.name or Path(a.pred).name
    print(json.dumps(r, indent=1))
