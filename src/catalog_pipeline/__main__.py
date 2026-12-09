"""Run the pipeline:  python -m catalog_pipeline --input datasheets --output catalog/catalog.xlsx

PDFs in -> Excel out, in one run. No LLM or AI model anywhere in this path.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import pdfplumber

from .build import add_derived, merge, quality_checks
from .excel import write_workbook
from .extract import _rows_from_layout, _rows_from_tables, extract_document
from .normalize import normalize_document


def cross_check(pdf_path: Path) -> list[str]:
    """Run both parsers on every page; report pages where they disagree."""
    out = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            a = [(r.spec_type, r.attribute, r.value) for r in _rows_from_tables(page, i)]
            b = [(r.spec_type, r.attribute, r.value) for r in _rows_from_layout(page, i)]
            if a and b and a != b:
                out.append(f"{pdf_path.name} p{i}: table and layout parsers disagree on {len(set(a) ^ set(b))} rows")
    return out


def run(input_dir: Path, output: Path, export_dir: Path | None = None) -> dict:
    pdfs = sorted(input_dir.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {input_dir}")

    all_values, log, n_rows = [], [], 0
    for pdf in pdfs:
        doc = extract_document(pdf)
        n_rows += len(doc.specs)
        values, issues = normalize_document(doc)
        all_values += values
        log += [f"{pdf.name}: {w}" for w in doc.warnings] + issues + cross_check(pdf)
        log.append(f"{pdf.name}: {len(doc.specs)} spec rows -> '{doc.title}'")

    products, flags = merge(all_values)
    add_derived(products)
    flags += quality_checks(products)
    log.insert(0, f"{len(pdfs)} PDFs, {n_rows} spec rows, {len(products)} products, {len(flags)} QA flags")
    log.insert(1, "Parser cross-check: every page parsed by both the ruled-table parser and the layout parser; "
                  "any disagreement is listed below.")

    output.parent.mkdir(parents=True, exist_ok=True)
    write_workbook(output, products, all_values, flags, log, len(pdfs))

    if export_dir:  # flat copies for the agent / diffing in git
        export_dir.mkdir(parents=True, exist_ok=True)
        cols = sorted({c for p in products.values() for c in p})
        with open(export_dir / "catalog.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for p in products.values():
                w.writerow({c: p[c].value for c in p})
        from .excel import _columns
        n = len(products)
        dictionary = [{"column": c, "group": g, "unit": u, "type": k, "description": d, "source_label": src,
                       "products_with_value": sum(1 for p in products.values() if c in p)}
                      for c, g, u, k, d, src in _columns() if any(c in p for p in products.values())]
        (export_dir / "data_dictionary.json").write_text(json.dumps(dictionary, indent=1, ensure_ascii=False))
        (export_dir / "qa_flags.json").write_text(json.dumps(
            [{"product_id": q.product_id, "severity": q.severity, "check": q.check, "detail": q.detail} for q in flags],
            indent=1, ensure_ascii=False))
        with open(export_dir / "catalog.json", "w") as f:
            json.dump([{c: {"value": v.value, "unit": v.unit, "source": v.source_file, "page": v.page,
                            "origin": v.origin} for c, v in p.items()} for p in products.values()],
                      f, indent=1, ensure_ascii=False)

    summary = {"pdfs": len(pdfs), "spec_rows": n_rows, "products": len(products), "qa_flags": len(flags),
               "output": str(output)}
    print(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Datasheet PDFs -> Excel product catalog (no LLM).")
    ap.add_argument("--input", type=Path, default=Path("datasheets"), help="folder of datasheet PDFs")
    ap.add_argument("--output", type=Path, default=Path("catalog/nvidia_marketplace_catalog.xlsx"))
    ap.add_argument("--export", type=Path, default=Path("catalog"), help="also write catalog.csv / catalog.json here")
    a = ap.parse_args()
    run(a.input, a.output, a.export)


if __name__ == "__main__":
    main()
