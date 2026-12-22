#!/usr/bin/env python3
"""Build real/manifest.json from shallow clones of the public invoice repos.

  python3 real/build_manifest.py --src /tmp/src

Each entry: id, source repo + commit + path, raw URL, licence, category, sha256, and `expected`
fields read from the invoice's own embedded e-invoice XML (Factur-X / ZUGFeRD / UBL) where it has
one. The PDFs themselves are NOT committed: run.py downloads them by URL into a cache.
"""
import argparse, hashlib, json, re, subprocess, urllib.parse
from pathlib import Path
import pikepdf
from xml.etree import ElementTree as ET

# repo dir -> (github slug, SPDX licence, category, path filter)
REPOS = {
  "xrechnung-zugferd-examples": ("normapi-com/xrechnung-zugferd-examples", "CC0-1.0", "de-zugferd", lambda p: p.startswith("examples/") and p.endswith("-zugferd.pdf")),
  "b2b": ("ZUGFeRD/b2b", "Apache-2.0", "de-zugferd", lambda p: p.startswith("FX/")),
  "mustangproject": ("ZUGFeRD/mustangproject", "Apache-2.0", "eu-einvoice", lambda p: "src/test/resources" in p and not re.search(r"invalid|corrupt|veraPDF|Empty|ORDER-X|XMLinvalid", p)),
  "zugferd": ("horstoeko/zugferd", "MIT", "de-zugferd", lambda p: p.startswith("tests/assets/pdf_") and "invalid" not in p and "plain" not in p),
  "i2d": ("polytechas/invoice2data", "MIT", "vendor-real", lambda p: p.endswith(".pdf")),
  "israeli-financial-docs-generator": ("refaelcodes/israeli-financial-docs-generator", "MIT", "he-synthetic", lambda p: re.match(r"0[1-5]_", p) is not None),
  "pdfbin": ("mintfax/pdfbin", "CC0-1.0", "us-synthetic", lambda p: re.search(r"invoice|receipt", p) is not None and p.endswith(".pdf")),
  "invoice-ocr-sample": ("wtb114/invoice-ocr-sample", "MIT", "us-synthetic", lambda p: p.endswith(".pdf")),
  # second set (found by search; licence taken from each repo's LICENSE file)
  "invoice-assistant": ("tenthdaylabs/invoice-assistant", "MIT", "in-gst-and-mixed", lambda p: p.startswith("samples/invoices/")),
  "shopify-invoice-test-pack": ("SalorWorks/shopify-invoice-test-pack", "CC-BY-4.0", "gulf-us-ca", lambda p: p.endswith("invoice.pdf")),
  "demo-ai-ocr-invoice": ("deskloom/demo-ai-ocr-invoice", "MIT", "jp-invoice", lambda p: p.startswith("samples/inv-")),
  "pdf-invoice-extractor": ("Ali83128/pdf-invoice-extractor", "MIT", "en-us-uk", lambda p: p.startswith("samples/")),
  "pdf-invoices-to-excel": ("NeilSuarezTech/pdf-invoices-to-excel", "MIT", "en-us-uk", lambda p: p.startswith("invoices/")),
  "nl-ocr-extraction-contracts-document-ai": ("ElliotOne/nl-ocr-extraction-contracts-document-ai", "MIT", "us-ap", lambda p: re.search(r"ap-100\d\.pdf", p) is not None),
  "typst-business-templates": ("casoon/typst-business-templates", "MIT", "multi-language", lambda p: re.match(r"examples/invoice-languages/(en-US|en|es|fr|it|pt|nl)/invoice\.pdf", p) is not None),
  "invoice-templates": ("klm-labs/invoice-templates", "CC-BY-4.0", "us-trade", lambda p: p.count("/") == 1 and p.split("/")[0] == p.split("/")[1][:-4]),
  "ap-invoice-processing-demo": ("sfc-gh-jkang/ap-invoice-processing-demo", "Apache-2.0", "us-ap", lambda p: re.search(r"sample_invoice_\d+\.pdf", p) is not None),
  "document-intelligence-code-samples": ("Azure-Samples/document-intelligence-code-samples", "MIT", "us-contoso", lambda p: re.search(r"Data/invoice/(invoice|sample-invoice|Invoice-6)\.pdf", p) is not None),
  "corpus": ("ZUGFeRD/corpus", "Apache-2.0", "fr-facturx", lambda p: "correct/FNFE-factur-x-examples" in p and p.endswith(".pdf")),
  "invoicesuite": ("horstoeko/invoicesuite", "MIT", "fr-facturx", lambda p: re.search(r"03_zugferdpdfdocumentreader_[25]\.pdf", p) is not None),
  "e-invoicing-test-fixtures": ("cannmatik/e-invoicing-test-fixtures", "MIT", "fr-peppol", lambda p: re.search(r"factur-x-1\.09|peppol-v2", p) is not None),
  "invoice-examples": ("lintvoice/invoice-examples", "MIT", "fr-facturx", lambda p: p == "examples/fr/valid.pdf"),
  "invoice-checker": ("trumangruelle/invoice-checker", "MIT", "en-synthetic", lambda p: p.startswith("pdf_samples/")),
}

def ln(tag): return tag.rsplit("}", 1)[-1]

def find(root, *path):
    """first descendant reached by walking the local names in order"""
    nodes = [root]
    for name in path:
        nxt = []
        for n in nodes:
            nxt += [c for c in n.iter() if ln(c.tag) == name and c is not n]
        nodes = nxt
        if not nodes: return None
    return nodes[0]

def txt(n): return n.text.strip() if n is not None and n.text else None

def xml_truth(pdf):
    try:
        with pikepdf.open(pdf) as doc:
            for name, spec in doc.attachments.items():
                if not name.lower().endswith(".xml"): continue
                data = spec.get_file().read_bytes()
                if b"Invoice" not in data and b"CrossIndustry" not in data: continue
                root = ET.fromstring(data)
                t = {"embeddedXml": name}
                if ln(root.tag) == "CrossIndustryInvoice":
                    t["invoiceNumber"] = txt(find(root, "ExchangedDocument", "ID"))
                    d = find(root, "ExchangedDocument", "IssueDateTime", "DateTimeString")
                    if d is not None and d.text:
                        s = d.text.strip(); t["invoiceDate"] = f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else s
                    for key, tag in (("currency", "InvoiceCurrencyCode"),):
                        n = find(root, "ApplicableHeaderTradeSettlement", tag)
                        if n is not None: t[key] = n.text
                    for key, tag in (("total", "GrandTotalAmount"), ("subtotal", "TaxBasisTotalAmount"), ("tax", "TaxTotalAmount"), ("duePayable", "DuePayableAmount")):
                        n = find(root, "SpecifiedTradeSettlementHeaderMonetarySummation", tag)
                        if n is not None and n.text: t[key] = float(n.text)
                    t["lineCount"] = sum(1 for n in root.iter() if ln(n.tag) == "IncludedSupplyChainTradeLineItem")
                    s = find(root, "SellerTradeParty", "Name")
                    if s is not None: t["vendor"] = s.text
                    return t
                if ln(root.tag) in ("Invoice", "CreditNote"):
                    t["invoiceNumber"] = txt(find(root, "ID"))
                    n = find(root, "IssueDate");  t["invoiceDate"] = n.text if n is not None else None
                    n = find(root, "DocumentCurrencyCode"); t["currency"] = n.text if n is not None else None
                    for key, tag in (("total", "TaxInclusiveAmount"), ("subtotal", "TaxExclusiveAmount"), ("duePayable", "PayableAmount")):
                        n = find(root, "LegalMonetaryTotal", tag)
                        if n is not None and n.text: t[key] = float(n.text)
                    t["lineCount"] = sum(1 for n in root.iter() if ln(n.tag) in ("InvoiceLine", "CreditNoteLine"))
                    return t
    except Exception as e:
        return {"xmlError": str(e)[:80]}
    return None

# "tax maths wrong" (rate vs amount) is deliberately not a must-not-pass: checks.passed only vouches for the printed arithmetic.
def sidecar_truth(d, repo, rel):
    """expected values from ground-truth files that ship next to the sample PDFs"""
    name = Path(rel).name; stem = Path(rel).stem
    try:
        if d == "invoice-assistant":
            j = json.load(open(repo / "samples/truth" / (stem + ".json"))); e = j["entry"]
            return {"invoiceNumber": e["invoice_number"], "invoiceDate": e["invoice_date"], "currency": e["currency"], "subtotal": e.get("subtotal"), "total": e.get("total"),
                    "tax": round(sum(t["amount"] for t in e.get("tax_lines", [])), 2) if e.get("tax_lines") else None, "lineCount": len(e["line_items"]), "vendor": e["supplier_name"], "truthFrom": "samples/truth", "tags": j.get("tags", []),
                    **({"mustNotPass": True, "total": None, "tax": None} if {"totals do not add up"} & set(j.get("tags", [])) else {})}
        if d == "pdf-invoice-extractor":
            e = json.load(open(repo / "samples/ground_truth.json"))[name]
            return {"invoiceNumber": e["invoice_number"], "invoiceDate": e["invoice_date"], "currency": e["currency"], "subtotal": float(e["subtotal"]), "tax": float(e["tax"]), "total": float(e["total"]), "lineCount": len(e["line_items"]), "vendor": e["vendor"], "truthFrom": "samples/ground_truth.json"}
        if d == "demo-ai-ocr-invoice":
            e = json.load(open(repo / "samples/expected" / (stem + ".json")))["data"]
            return {"invoiceNumber": e["documentNumber"], "invoiceDate": e["issueDate"], "currency": e["currency"], "subtotal": e["subtotal"], "total": e["total"], "tax": round(sum(t["tax"] for t in e["taxBreakdown"]), 2), "lineCount": len(e["lineItems"]), "truthFrom": "samples/expected"}
        if d == "shopify-invoice-test-pack":
            e = json.load(open((repo / rel).parent / "expected.json"))
            return {"invoiceNumber": e["invoiceNumber"], "invoiceDate": e["invoiceDate"], "currency": e["currency"], "subtotal": e["subtotal"], "tax": e["tax"], "total": e["total"], "lineCount": len(e["lines"]), "language": e["language"], "truthFrom": "fixtures/*/expected.json"}
    except (KeyError, FileNotFoundError, TypeError, ValueError):
        return None
    return None

CLEAN_ONLY = {"demo-ai-ocr-invoice": re.compile(r"inv-(01|02|03|09|10)-")}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--src", required=True, action="append"); ap.add_argument("--out", default=str(Path(__file__).with_name("manifest.json")))
    a = ap.parse_args(); entries = []; seen = set()
    for d, (slug, lic, cat, keep) in REPOS.items():
        repo = next((Path(s) / d for s in a.src if (Path(s) / d).exists()), None)
        if repo is None: continue
        sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        for f in sorted(repo.rglob("*.pdf")):
            rel = f.relative_to(repo).as_posix()
            if not keep(rel): continue
            raw = f"https://raw.githubusercontent.com/{slug}/{sha}/" + urllib.parse.quote(rel)
            e = {"id": f"{d}/{rel}", "category": cat, "source": f"https://github.com/{slug}", "commit": sha, "path": rel, "url": raw,
                 "license": lic, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": f.stat().st_size}
            h = e["sha256"]
            if h in seen: continue
            seen.add(h)
            if d in CLEAN_ONLY and not CLEAN_ONLY[d].search(rel): continue
            tr = xml_truth(f) or sidecar_truth(d, repo, rel)
            if tr: e["expected"] = tr
            entries.append(e)
    Path(a.out).write_text(json.dumps({"version": 1, "note": "PDFs are fetched by URL, never committed. expected = read from each PDF's embedded XML unless hand-verified.", "invoices": entries}, indent=1))
    print(len(entries), "entries,", sum(1 for e in entries if "expected" in e), "with embedded-XML truth")
main()
