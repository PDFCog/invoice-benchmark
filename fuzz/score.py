import json, re, sys, collections
RES = sys.argv[1] if len(sys.argv) > 1 else __import__("os").path.join(__import__("os").environ.get("TMPDIR", "/tmp"), "pdfcog-fuzz", "results.jsonl")
amt = lambda v: v.get("amount") if isinstance(v, dict) else v
eq = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 0.005)
norm = lambda s: re.sub(r"\s+", " ", (s or "")).strip().lower()

def compare(T, o):
    probs = []
    ti, oi = T["items"], o.get("items") or []
    if len(ti) != len(oi): probs.append(f"A:items count {len(oi)} != {len(ti)}")
    else:
        for k, (a, b) in enumerate(zip(ti, oi)):
            for f in ("amount", "quantity", "unitPrice"):
                if not eq(a[f], b[f]):
                    cat = "A" if f == "amount" else ("D" if b[f] is None else "E")
                    probs.append(f"{cat}:item{k}.{f} {b[f]} != {a[f]}")
    desc = [] if len(ti) != len(oi) else [k for k, (a, b) in enumerate(zip(ti, oi)) if norm(a["description"]) != norm(b["description"])]
    F = o.get("fields", {})
    sub_t = T["subtotal"] if T.get("subtotal_printed", True) else None
    for name, truth in (("subtotal", sub_t), ("total", T["total"]), ("tax", None if T["tax_kind"] == "none" and T["template"] == "invoice" else T["tax"])):
        got = amt(F.get(name))
        if got is not None and (truth is None or not eq(got, truth)): probs.append(f"{'C' if name == 'tax' else 'B'}:{name} {got} != {truth}")
    return probs, desc

def fam(T):
    return T["family"] + ("/" + T.get("receipt_style", "") if T["family"] == "receipt" else "")

rows = [json.loads(l) for l in open(RES)]
crash = [r for r in rows if "crash" in r]
rows = [r for r in rows if "crash" not in r]
stats = collections.defaultdict(lambda: collections.Counter())
fp_clean, fp_err, desc_only, engine_err = [], [], [], []
f1 = collections.defaultdict(lambda: [0, 0, 0])
fieldacc = collections.defaultdict(lambda: collections.Counter())
for r in rows:
    T, o = r["T"], r["out"]
    if "fields" not in o: engine_err.append((r["seed"], o)); continue
    fm = fam(T)
    passed = (o.get("checks") or {}).get("passed")
    s = stats[fm]; s["n"] += 1
    if T["error"]:
        s["err"] += 1
        if passed is True: s["err_passed"] += 1; fp_err.append(r)
        continue
    s["clean"] += 1
    probs, desc = compare(T, o)
    if passed is True:
        s["passed"] += 1
        if probs: fp_clean.append((r, probs))
        elif desc: desc_only.append((r, desc))
    # line item F1 (exact amount+qty+price; description ignored) multiset match
    ti = [(round(i["amount"], 2), i["quantity"], i["unitPrice"]) for i in T["items"]]
    oi = [(round(i["amount"], 2) if i["amount"] is not None else None, i["quantity"], i["unitPrice"]) for i in o.get("items") or []]
    c1, c2 = collections.Counter(ti), collections.Counter(oi)
    tp = sum((c1 & c2).values())
    f1[fm][0] += tp; f1[fm][1] += len(oi); f1[fm][2] += len(ti)
    F = o["fields"]
    if T["template"] == "invoice":
        fa = fieldacc["invoice"]; fa["n"] += 1
        fa["invoiceNumber"] += (F.get("invoiceNumber") == T["invoiceNumber"])
        fa["invoiceDate"] += (F.get("invoiceDate") == T["invoiceDate"])
    else:
        fa = fieldacc["receipt"]; fa["n"] += 1
        fa["date"] += (F.get("date") == T["invoiceDate"])
    fa["total"] += eq(amt(F.get("total")), T["total"])
    fa["subtotal"] += eq(amt(F.get("subtotal")), T["subtotal"] if T.get("subtotal_printed", True) else None)

print(f"docs {len(rows)} crashes {len(crash)} engine_errors {len(engine_err)}")
print(f"{'family':22} {'n':>5} {'clean':>5} {'pass':>5} {'pass%':>6} {'err':>4} {'errPass':>7}  P     R     F1")
tot = collections.Counter()
for fm in sorted(stats):
    s = stats[fm]; tp, npred, ntrue = f1[fm]
    P = tp / npred if npred else 0; R = tp / ntrue if ntrue else 0; F = 2 * P * R / (P + R) if P + R else 0
    print(f"{fm:22} {s['n']:5} {s['clean']:5} {s['passed']:5} {100*s['passed']/max(1,s['clean']):5.1f}% {s['err']:4} {s['err_passed']:7}  {P:.3f} {R:.3f} {F:.3f}")
    tot.update(s)
print("ALL", dict(tot), f"pass% {100*tot['passed']/max(1,tot['clean']):.1f}")
print("field accuracy:", {k: {f: f"{v}/{c['n']}" for f, v in c.items() if f != 'n'} for k, c in fieldacc.items()})
print(f"\nFALSE PASS on clean docs: {len(fp_clean)}")
cats = collections.Counter(min(x[0] for x in p) for r, p in fp_clean)
print("  by worst category (A item amount/count, B subtotal/total, C tax, D qty/price null, E qty/price wrong):", dict(sorted(cats.items())))
for r, p in sorted(fp_clean, key=lambda rp: min(x[0] for x in rp[1]))[:400]: print(" ", r["seed"], fam(r["T"]), r["T"]["region"], r["T"]["extras"], r["T"]["tax_kind"], [n for n in r["T"]["notes"] if n], p[:3])
print(f"\nFALSE PASS on error-injected docs: {len(fp_err)}")
by = collections.Counter((r["T"]["error"]["kind"], r["T"]["error"]["size"] if "size" in r["T"]["error"] else "?") for r in fp_err)
print("  by kind/size:", dict(by))
errall = collections.Counter((r["T"]["error"]["kind"], r["T"]["error"].get("size", "?")) for r in rows if r["T"]["error"] and "fields" in r["out"])
print("  injected by kind/size:", dict(errall))
for r in fp_err[:80]:
    e = r["T"]["error"]; print("  ", r["seed"], fam(r["T"]), e, "sub", r["T"]["subtotal"], "total", r["T"]["total"])
print(f"\ndescription-only mismatches on passed docs: {len(desc_only)}")
for r, d in desc_only[:15]:
    k = d[0]; print("  ", r["seed"], repr(r["T"]["items"][k]["description"][:70]), "->", repr((r["out"]["items"][k]["description"] or "")[:70]))
print("engine errors:", engine_err[:5]); print("crashes:", [c["crash"][-300:] for c in crash[:3]])
