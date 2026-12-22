"""Tiny stdlib client for PDFCog's invoice reader (POST /api/v1/pdf/parse-document, templateId=invoice).

Set PDFCOG_API_KEY (free key: https://pdfcog.com/signup/). Used by adapters/pdfcog_api.py,
fuzz/run_api.py and real/run.py. Rate limits are retried with backoff.
"""
import json, os, time, urllib.error, urllib.request, uuid

BASE = os.environ.get("PDFCOG_BASE", "https://api.pdfcog.com").rstrip("/")


def _call(url, key, data=None, boundary=None):
    headers = {"Authorization": "Bearer " + key}
    if data is not None:
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    for attempt in range(8):
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            return json.load(urllib.request.urlopen(req, timeout=120))
        except urllib.error.HTTPError as ex:
            if ex.code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            return {"error": f"HTTP {ex.code} {ex.read()[:150]!r}"}
        except (urllib.error.URLError, TimeoutError) as ex:
            time.sleep(2 * (attempt + 1))
            last = str(ex)
    return {"error": "rate limited or unreachable"}


def parse_invoice(pdf_path, key=None, base=None, template="invoice"):
    """Return the parse-document answer (template: "invoice" or "receipt"): {fields, items, checks, ...} or {"error": ...}."""
    key = key or os.environ.get("PDFCOG_API_KEY")
    if not key:
        raise SystemExit("set PDFCOG_API_KEY (free key: https://pdfcog.com/signup/)")
    base = (base or BASE).rstrip("/")
    b = uuid.uuid4().hex

    def part(name, value, filename=None):
        head = f'--{b}\r\nContent-Disposition: form-data; name="{name}"'
        if filename:
            head += f'; filename="{filename}"\r\nContent-Type: application/pdf'
        raw = value if isinstance(value, bytes) else value.encode()
        return (head + "\r\n\r\n").encode() + raw + b"\r\n"

    with open(pdf_path, "rb") as fh:
        body = part("file", fh.read(), "invoice.pdf") + part("templateId", template) + f"--{b}--\r\n".encode()
    r = _call(base + "/api/v1/pdf/parse-document", key, body, b)
    if "statusUrl" in r:  # the call became a job: follow it
        for _ in range(120):
            s = _call(base + r["statusUrl"], key)
            if s.get("status") == "ready":
                return _call(base + s["resultUrl"], key)
            if s.get("status") in ("failed", "cancelled") or "error" in s:
                return {"error": str(s)[:150]}
            time.sleep(1)
        return {"error": "timeout"}
    return r
