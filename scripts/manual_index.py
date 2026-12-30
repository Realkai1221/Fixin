"""Rebuild the local page-text index. Source PDFs stay separate from the code."""
import json
from pathlib import Path
import re

from pypdf import PdfReader

data = Path(__file__).resolve().parents[1] / "data"
manuals = {}
for pdf in sorted((data / "manuals").glob("*.pdf")):
    reader = PdfReader(pdf)
    pages = [re.sub(r"\s+", " ", page.extract_text() or "").strip() for page in reader.pages]
    print(pdf.name, len(pages), "pages;", sum(bool(line) for line in pages), "with text", flush=True)
    manuals[pdf.stem] = pages
if not manuals or set(manuals) - {"awg", "awg5000", "scope", "hall", "dmm", "michelson"}:
    raise SystemExit("Add one or more named PDFs to data/manuals/ as described in data/SOURCES.md.")
out = data / "manual-text.json"
tmp = out.with_suffix(".tmp")
tmp.write_text(json.dumps(manuals, ensure_ascii=False), encoding="utf-8")
tmp.replace(out)
