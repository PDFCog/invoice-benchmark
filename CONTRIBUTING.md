# Contributing

Thanks for helping make this a better test.

## Good things to send

- **A result you cannot reproduce.** Every number in the README comes with a command. If your run gives a
  different number, open an issue with the command, the date and your output.
- **An invoice the reader gets wrong.** If you may share the file, attach it or link to it, and say which
  field is wrong. Please do not post invoices with real personal or customer data in a public issue; email
  <contact@pdfcog.com> instead.
- **An adapter for another reader.** Put it in `adapters/`. It should take `--pdfs` and `--out` like the two
  that are there, and write one `<id>.json` per invoice. Read that vendor's terms before you publish its
  numbers.
- **New layouts for the generators.** A new family should come with its own seed range, so earlier results
  stay reproducible.
- **More published invoices** for `real/manifest.json`. Each entry needs the source repository, the commit,
  the licence, a sha256 and the expected fields. Only add files whose licence allows reuse; we link to them
  and do not copy them.

## Setup

```bash
git clone https://github.com/PDFCog/invoice-benchmark
cd invoice-benchmark
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python3 generate.py --out data --count 60 --seed 1
python3 adapters/rules_baseline.py --pdfs data --out results/baseline
python3 score.py --truth data --pred results/baseline
```

`scanify.py` also needs `pdftoppm` (Poppler).

## Rules for results

Fixed seeds. Raw outputs committed. The system's version and the date stated. And show where it loses: a
result table without the misses will not be merged.

By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).
