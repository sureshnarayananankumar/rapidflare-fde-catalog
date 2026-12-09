"""Step 1 - read PDFs.

Turns one datasheet PDF into a RawDocument: title, summary paragraph and a
list of (spec type, attribute, value) rows, each tagged with the page it was
found on and the method that found it. No LLM, no network: pdfplumber only.

Two extraction paths:
  1. "table"  - pdfplumber's ruled-table detection (works on every sheet in
                this batch).
  2. "layout" - fallback for pages with no detected table. Uses the x position
                of the "Spec type / Attribute / Value" header words to cut each
                line into three columns, and glues wrapped lines onto the row
                above. This is what keeps the pipeline alive when a vendor
                ships a sheet without table rulings.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

HEADER = ("Spec type", "Attribute", "Value")
PAGE_FOOTER = re.compile(r"^Page \d+$")


@dataclass
class RawSpec:
    spec_type: str
    attribute: str
    value: str
    page: int
    method: str  # "table" | "layout"


@dataclass
class RawDocument:
    source_file: str
    title: str
    summary: str
    summary_page: int
    specs: list[RawSpec] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean(cell: str | None) -> str:
    if cell is None:
        return ""
    # Wrapped cells come back with newlines; join them with a space.
    return re.sub(r"\s+", " ", cell.replace("\n", " ")).strip()


def _title_and_summary(page) -> tuple[str, str]:
    """Title = first text line. Summary = every line until 'Specifications'."""
    text = page.extract_text() or ""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return "", ""
    title = lines[0]
    summary_lines = []
    for line in lines[1:]:
        if line.startswith("Specifications") or line.startswith("Spec type"):
            break
        summary_lines.append(line)
    return title, " ".join(summary_lines)


def _rows_from_tables(page, page_no: int) -> list[RawSpec]:
    rows: list[RawSpec] = []
    for table in page.extract_tables():
        for raw in table:
            cells = [_clean(c) for c in raw]
            if len(cells) < 3:
                continue
            spec_type, attribute, value = cells[0], cells[1], " ".join(cells[2:]).strip()
            if (spec_type, attribute, value) == HEADER or not attribute:
                continue
            rows.append(RawSpec(spec_type, attribute, value, page_no, "table"))
    return rows


def _rows_from_layout(page, page_no: int) -> list[RawSpec]:
    """Fallback: split lines into columns using the header word positions."""
    words = page.extract_words()
    header = {w["text"]: w["x0"] for w in words if w["text"] in ("Spec", "Attribute", "Value")}
    if not {"Spec", "Attribute", "Value"} <= header.keys():
        return []
    x_attr, x_val = header["Attribute"] - 2, header["Value"] - 2
    header_top = min(w["top"] for w in words if w["text"] == "Attribute")

    lines: dict[int, list[dict]] = {}
    for w in words:
        if w["top"] <= header_top + 2:
            continue
        lines.setdefault(round(w["top"]), []).append(w)

    rows: list[RawSpec] = []
    for top in sorted(lines):
        ws = sorted(lines[top], key=lambda w: w["x0"])
        text = " ".join(w["text"] for w in ws)
        if PAGE_FOOTER.match(text):
            continue
        col = lambda lo, hi: " ".join(w["text"] for w in ws if lo <= w["x0"] < hi)
        st, at, va = col(0, x_attr), col(x_attr, x_val), col(x_val, 10_000)
        if not st and rows:  # continuation of a wrapped row
            prev = rows[-1]
            prev.attribute = f"{prev.attribute} {at}".strip()
            prev.value = f"{prev.value} {va}".strip()
        elif at:
            rows.append(RawSpec(st, at, va, page_no, "layout"))
    return rows


def extract_document(pdf_path: Path) -> RawDocument:
    with pdfplumber.open(pdf_path) as pdf:
        title, summary = _title_and_summary(pdf.pages[0])
        doc = RawDocument(pdf_path.name, title, summary, summary_page=1)
        for i, page in enumerate(pdf.pages, start=1):
            rows = _rows_from_tables(page, i)
            if not rows:
                rows = _rows_from_layout(page, i)
                if rows:
                    doc.warnings.append(f"page {i}: no ruled table, used layout fallback")
            doc.specs.extend(rows)
    if not doc.specs:
        doc.warnings.append("no spec rows found")
    return doc
