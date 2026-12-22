"""Fuzz PDFCog's hosted invoice/receipt reader: seeded random invoices (gen.py) with ground truth, some with a
deliberate error, through POST /api/v1/pdf/parse-document. Precision is the point: when checks.passed is true,
the items and totals must be right. Usage (from the repo root):

  PDFCOG_API_KEY=... python3 fuzz/run_api.py 30000 30040 2     # seeds [a, b), 2 threads
  python3 fuzz/score.py $TMPDIR/pdfcog-fuzz/results.jsonl
  python3 fuzz/errpass.py $TMPDIR/pdfcog-fuzz/results.jsonl

One seed is one API request on your plan, so a few thousand seeds needs a plan with that many requests.
"""
import json, os, sys, traceback
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, ".."))
import gen
from pdfcog_api import parse_invoice

WORK = os.path.join(os.environ.get("TMPDIR", "/tmp"), "pdfcog-fuzz")
RES = os.environ.get("RES", os.path.join(WORK, "results.jsonl"))
os.makedirs(WORK, exist_ok=True)

def one(seed):
    try:
        pdf, T = gen.gen(seed)
        out = parse_invoice(pdf, template=T["template"])
        return {"seed": seed, "T": T, "out": out}
    except Exception:
        return {"seed": seed, "crash": traceback.format_exc()}

if __name__ == "__main__":
    a, b = int(sys.argv[1]), int(sys.argv[2]); nw = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    with ThreadPoolExecutor(nw) as ex, open(RES, "a") as fh:
        for r in ex.map(one, range(a, b)):
            fh.write(json.dumps(r, default=str) + "\n"); fh.flush()
