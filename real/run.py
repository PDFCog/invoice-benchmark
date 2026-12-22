#!/usr/bin/env python3
"""Run the real-world invoice corpus through PDFCog's invoice parser and score it against manifest.json.

  PDFCOG_API_KEY=... python3 real/run.py     # https://api.pdfcog.com (or --base URL)
  options: --only SUBSTR  --category CAT  --cache DIR  --out results.json  --jobs N

PDFs are downloaded by URL into a cache (sha256-checked) and never committed. Truth = `expected` in
manifest.json (read from each PDF's embedded e-invoice XML, or hand-verified). A field with no truth is
not scored. Prints a per-category table and every miss. Uses only the standard library. Each invoice is one API request on your plan.
"""
import argparse, concurrent.futures as cf, hashlib, json, os, re, sys, tempfile, time, urllib.request, urllib.error, uuid
from pathlib import Path

HERE = Path(__file__).parent

def fetch(e, cache):
    p = cache / (e["sha256"][:16] + ".pdf")
    if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == e["sha256"]: return p
    req = urllib.request.Request(e["url"], headers={"User-Agent": "pdfcog-invoice-corpus"})
    data = urllib.request.urlopen(req, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != e["sha256"]: raise RuntimeError("sha256 changed: " + e["url"])
    p.write_bytes(data); return p

def run_api(pdf, base, key):
    b = uuid.uuid4().hex
    def part(n, v, f=None):
        h = f'--{b}\r\nContent-Disposition: form-data; name="{n}"' + (f'; filename="{f}"\r\nContent-Type: application/pdf' if f else "") + "\r\n\r\n"
        return h.encode() + (v if isinstance(v, bytes) else v.encode()) + b"\r\n"
    body = part("file", pdf.read_bytes(), "invoice.pdf") + part("templateId", "invoice") + f"--{b}--\r\n".encode()
    def call(url, data=None):
        for attempt in range(6):
            req = urllib.request.Request(url, data=data, headers={"Authorization": "Bearer " + key, **({"Content-Type": "multipart/form-data; boundary=" + b} if data else {})})
            try: return json.load(urllib.request.urlopen(req, timeout=120))
            except urllib.error.HTTPError as ex:
                if ex.code == 429: time.sleep(5 * (attempt + 1)); continue
                return {"error": f"HTTP {ex.code} {ex.read()[:150]!r}"}
        return {"error": "rate limited"}
    r = call(base + "/api/v1/pdf/parse-document", body)
    if "statusUrl" in r:
        for _ in range(120):
            s = call(base + r["statusUrl"])
            if s.get("status") == "ready": return call(base + s["resultUrl"])
            if s.get("status") in ("failed", "cancelled") or "error" in s: return {"error": str(s)[:150]}
            time.sleep(1)
        return {"error": "timeout"}
    return r

def money(v): return v.get("amount") if isinstance(v, dict) else None

def norm(res):
    f = res.get("fields", {})
    cur = next((v.get("currency") for k in ("total", "subtotal", "tax") if isinstance((v := f.get(k)), dict) and v.get("currency")), None)
    return {"invoiceNumber": f.get("invoiceNumber"), "invoiceDate": f.get("invoiceDate"), "currency": cur, "total": money(f.get("total")), "subtotal": money(f.get("subtotal")), "tax": money(f.get("tax")),
            "lineCount": len(res.get("items") or []), "passed": (res.get("checks") or {}).get("passed")}

def same_num(a, b): return a is not None and b is not None and abs(float(a) - float(b)) < 0.005
def iso(d):
    if not d: return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(d)); return "-".join(m.groups()) if m else str(d)
def norm_id(s): return re.sub(r"[^A-Za-z0-9]", "", str(s or "")).lower()

def score(got, exp):
    """field -> True / False; fields without truth are left out"""
    out = {}
    if exp.get("invoiceNumber"): out["invoiceNumber"] = norm_id(got["invoiceNumber"]) == norm_id(exp["invoiceNumber"])
    if exp.get("invoiceDate"): out["invoiceDate"] = iso(got["invoiceDate"]) == iso(exp["invoiceDate"])
    if exp.get("currency"): out["currency"] = got["currency"] == exp["currency"]
    # total may legitimately be the gross or the amount due (prepayments, credits)
    if exp.get("total") is not None: out["total"] = same_num(got["total"], exp["total"]) or same_num(got["total"], exp.get("duePayable"))
    if exp.get("subtotal") is not None: out["subtotal"] = same_num(got["subtotal"], exp["subtotal"])
    if exp.get("tax") is not None: out["tax"] = same_num(got["tax"], exp["tax"]) or (exp["tax"] == 0 and got["tax"] is None)
    if exp.get("lineCount"): out["lineCount"] = got["lineCount"] == exp["lineCount"]
    # a document whose printed totals do not add up must never be vouched for
    if exp.get("mustNotPass"): out["notPassed"] = got["passed"] is not True
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://api.pdfcog.com"); ap.add_argument("--only"); ap.add_argument("--category")
    ap.add_argument("--cache", default=str(Path(tempfile.gettempdir()) / "pdfcog-invoice-corpus")); ap.add_argument("--out"); ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--manifest", default=str(HERE / "manifest.json"))
    a = ap.parse_args()
    key = os.environ.get("PDFCOG_API_KEY")
    if not key: sys.exit("set PDFCOG_API_KEY")
    cache = Path(a.cache); cache.mkdir(parents=True, exist_ok=True)
    ents = [e for e in json.load(open(a.manifest))["invoices"] if (not a.only or a.only in e["id"]) and (not a.category or e["category"] == a.category)]
    def one(e):
        t = time.time()
        try:
            pdf = fetch(e, cache)
            res = run_api(pdf, a.base.rstrip("/"), key)
        except Exception as ex: res = {"error": str(ex)[:150]}
        if "error" in res: return {"id": e["id"], "category": e["category"], "error": res["error"], "s": round(time.time() - t, 1)}
        g = norm(res)
        return {"id": e["id"], "category": e["category"], "got": g, "score": score(g, e.get("expected", {})), "ocr": bool(res.get("ocr")), "warnings": res.get("warnings", [])[:4], "s": round(time.time() - t, 1)}
    with cf.ThreadPoolExecutor(a.jobs) as ex: rows = list(ex.map(one, ents))
    byid = {e["id"]: e for e in ents}
    cats = {}
    for r in rows:
        c = cats.setdefault(r["category"], {"n": 0, "err": 0, "pass": 0, "fields": {}})
        c["n"] += 1
        if "error" in r: c["err"] += 1; continue
        c["pass"] += r["got"]["passed"] is True
        for k, v in r["score"].items():
            x = c["fields"].setdefault(k, [0, 0]); x[0] += bool(v); x[1] += 1
    print(f"{len(rows)} invoices, against {a.base}")
    for c, v in sorted(cats.items()):
        print(f"\n[{c}] n={v['n']} errors={v['err']} checks.passed=true: {v['pass']}")
        print("  " + "  ".join(f"{k} {x[0]}/{x[1]}" for k, x in sorted(v["fields"].items())))
    wrong = lambda r: [k for k, v in r["score"].items() if not v and r["got"].get(k) is not None]  # read, but not what the truth says
    fp = [r for r in rows if "got" in r and r["got"]["passed"] is True and wrong(r)]
    done = [r for r in rows if "got" in r and r["got"]["passed"] is True]
    print(f"\nchecks.passed=true on {len(done)} invoices; {len(fp)} of them with a WRONG value in some field (worst failure; a field left empty is not counted):")
    for r in fp: print("  FALSE PASS", r["id"], {k: (r["got"][k], byid[r["id"]]["expected"].get(k)) for k in wrong(r)})
    print("\nMisses:")
    for r in rows:
        if "error" in r: print(f"  ERROR {r['id']}: {r['error']}"); continue
        bad = [k for k, v in r["score"].items() if not v]
        # a wrong passed:true is the worst failure: the totals check vouched for a bad read
        if bad: print(f"  {r['id']}: wrong {bad} got={ {k: r['got'].get(k) for k in bad} } want={ {k: byid[r['id']]['expected'].get(k) for k in bad} } passed={r['got']['passed']}")
    if a.out: Path(a.out).write_text(json.dumps(rows, indent=1))
main()
