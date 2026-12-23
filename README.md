<div align="center">

<img src="https://pdfcog.com/logo-512.png" width="88" alt="PDFCog logo">

# PDFCog invoice benchmark

**Test any invoice reader. See exactly how PDFCog's does, misses included.**

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Invoices](https://img.shields.io/badge/published%20invoices-286-informational)](real/manifest.json)
[![Wrong-value passes](https://img.shields.io/badge/wrong--value%20passes-0%20of%20131-success)](#286-published-invoices)
[![Results page](https://img.shields.io/badge/results-pdfcog.com%2Fbenchmark-black)](https://pdfcog.com/benchmark/)

[Quick start](#quick-start) · [Results](#our-results-for-pdfcogs-built-in-invoice-template) · [What we have not tested](#what-we-have-not-tested) · [Licences](#data-and-licences)

</div>

---

Tools and data to test an invoice reader, and the results we publish for PDFCog's. Everything here runs
against the **hosted** [PDFCog API](https://pdfcog.com/invoice-parser-api/) or any other system you
write an adapter for. It does not contain PDFCog's reading engine.

> [!NOTE]
> Every number in this README comes with the command that reproduces it. Results page:
> <https://pdfcog.com/benchmark/>.

```mermaid
flowchart LR
    G["generate.py<br/>seeded invoices + truth"] --> A["adapters/<br/>your system or PDFCog API"]
    R["real/manifest.json<br/>286 published invoices by URL"] --> A
    F["fuzz/gen.py<br/>deliberate errors"] --> A
    A --> S["score.py<br/>fields, line items, wrong passes"]
```

## What is in here

| Part | What it does |
|---|---|
| `generate.py`, `generate_holdout.py`, `generate_holdout2.py` | Seeded generators of synthetic invoices (PDF) with the right answer stored beside each file. |
| `scanify.py` | Turns those PDFs into image-only scans (tilt, blur, noise, JPEG) to test OCR. |
| `score.py` | Keyless scorer: header fields (exact match), line items (precision, recall, F1) and consistency. |
| `adapters/` | `pdfcog_api.py` (the hosted API) and `rules_baseline.py` (a simple pdfplumber baseline). Write your own for other systems. |
| `fuzz/` | Generator 1 of the fuzz sets (14 layout families, about 28% of documents carry a deliberate error; written by our QA, not tuned on) and scripts that count **wrong passes**: invoices where `checks.passed` was true but a value was wrong. |
| `real/` | A manifest of 286 invoices that other people published for reuse, with source repo, commit, licence, sha256 and the expected fields. The PDFs are **not** in this repo: `real/run.py` downloads them from their sources. |
| `results/` | Per-invoice results and every miss from our run on the published invoices. |

## Quick start

```bash
pip install -r requirements.txt            # generators and adapters (scanify also needs pdftoppm)
export PDFCOG_API_KEY=pdfcog_live_...       # free key: https://pdfcog.com/signup/

python3 generate.py --out data --count 60 --seed 1
python3 adapters/pdfcog_api.py --pdfs data --out results/pdfcog
python3 score.py --truth data --pred results/pdfcog --name pdfcog
```

`score.py` needs no key, so anyone can re-score published outputs. Each API call is one request on
your PDFCog plan; check the plan's limits before you run thousands.

Published invoices (downloaded by URL, sha256 checked):

```bash
python3 real/run.py --jobs 3 --out out.json     # all 286
python3 real/run.py --category fr-facturx       # one group
```

Fuzzing the totals check (seeds are `[a, b)`):

```bash
python3 fuzz/run_api.py 30000 30100 2
python3 fuzz/score.py /tmp/pdfcog-fuzz/results.jsonl
python3 fuzz/errpass.py /tmp/pdfcog-fuzz/results.jsonl
```

> [!TIP]
> Rules for published results: fixed seeds, commit raw outputs, state each system's version and date,
> check each vendor's terms before publishing its numbers, and show where it loses.

## Our results for PDFCog's built-in `invoice` template

Run on 21 December 2026 against the live API, engine at commit `395de1a` of our private repo.

### 286 published invoices

285 of 286 were read (the one error is a scan with no readable text). `checks.passed` was true on 131,
and **0 of those had a wrong value**. The other 154 came back false or null, so a person looks.
Right answers come from each invoice's own embedded e-invoice data (Factur-X, ZUGFeRD, XRechnung) or
from ground-truth files that shipped with the samples, not from our engine.

| Field | Right |
|---|---|
| Invoice date | 198 of 204 (97%) |
| Total | 195 of 203 (96%) |
| Currency | 194 of 204 (95%) |
| Subtotal | 176 of 204 (86%) |
| Invoice number | 168 of 203 (83%) |
| Tax | 157 of 203 (77%) |
| Line item count | 146 of 192 (76%) |

`results/real-invoice-results.local-engine-round3.json` and `results/real-invoice-misses.local-engine-round3.md`
are the per-invoice records and every miss from the run on the **text-layer** PDFs (the same engine without
OCR); the counts above also include the scans, read by OCR through the API. Several layouts in the set
are technical test layouts (two-line item rows) and score lower than real-looking invoices.

### Synthetic invoices

Line item F1 for the built-in invoice template. The engine was tuned on the first set; the other two
were held back, then fixed against, so **none of the three is a clean test any more**.

| Engine | Tuning (`generate.py`) | Held-out 1 | Held-out 2, first look |
|---|---|---|---|
| Before 20 December | 0.36 | 0.05 | 0.61 |
| First fix, live 20 December | 1.00 | 0.71 | 0.81 |
| Self-correcting reads, untouched | 1.00 | 0.98 | 0.87 |

Re-run through the public API on 22 December 2026 (seeds are the generators' defaults: `generate.py --count 60 --seed 1`, `generate_holdout.py`, `generate_holdout2.py`, then `adapters/pdfcog_api.py` and `score.py`): line item F1 1.00 on the tuning set, 0.98 on held-out 1 and 1.00 on held-out 2. The invoice date was wrong on 4 of the 60 tuning invoices (the generator prints day-first and month-first dates at random, and the engine has to guess the order).

### Can a passed totals check be trusted?

Fresh seeds each time, from `fuzz/gen.py` (written by our QA, not tuned on). These counts are **local-engine runs** (our engine run directly, not through the API) and are being re-run through the public API; reproduce a row with `python3 fuzz/run_api.py 30000 33200 2`, then `fuzz/score.py` and `fuzz/errpass.py` (about 3,200 API requests):

| Set | Clean documents passed with a wrong value | Deliberate errors that still passed |
|---|---|---|
| First round, before the fixes | 117 of 1,172 (10%) | 190 of 897 (21%) |
| Generator 1, fresh seeds (30000-33199) | 2 of 1,459 (0.14%) | 0 of 915 |
| Generator 1, newer seeds (50000-52399) | 1 of 1,143 (0.09%) | 0 of 653 |

A 60-seed sample (30000-30059) through the public API on 22 December 2026: 15 carried a deliberate error and none of those passed.

> [!WARNING]
> The check is not perfect: 3 of 2,602 clean invoices in these two rows (about 1 in 870) got `true` with a wrong value. Spot-check a sample.

About 64% of clean documents pass; the rest come back false or null for a person to look at.

### What we have not tested

- Real customer invoices. The published invoices were made for sharing; the rest are generated.
- Other vendors. We publish no comparison, and will add one only after reading each vendor's terms.
- Non-Latin text beyond a few Japanese and Hebrew samples (Hebrew has no expected values), handwriting,
  and photos taken at an angle.
- Very long invoices beyond the page and row limits, which return null.

The synthetic-set numbers (line item F1 and the fuzz table) are local-engine runs, not API runs; the
generators are deterministic, so you can regenerate the same files from the same seeds and check the API.
Open an issue if your run differs.

## Data and licences

- Code: MIT (see `LICENSE`).
- Generated invoices are made by the scripts here; there is nothing to download.
- `real/manifest.json` lists third-party sample invoices by URL with each source repo's licence
  (CC0-1.0, MIT, Apache-2.0, CC-BY-4.0). Their PDFs stay in their repos; this repo holds only links,
  checksums and field values. Four invoice2data samples are real vendor invoices, used by link only.
