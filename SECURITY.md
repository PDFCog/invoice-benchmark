# Security policy

Please do not open a public issue for a security problem.

Report it through [private vulnerability reporting](https://github.com/PDFCog/invoice-benchmark/security/advisories/new)
on GitHub, or by email to <contact@pdfcog.com> with "security" in the subject. This covers the scripts in
this repository and the hosted PDFCog API they call. We aim to answer within three working days.

Two things to know when you run the scripts:

- `real/run.py` downloads sample invoices from other people's repositories, by the URLs in
  `real/manifest.json`, and checks each file's sha256 before using it.
- Keep your API key in the `PDFCOG_API_KEY` environment variable. Do not commit it, and check that results
  you publish do not contain it.
