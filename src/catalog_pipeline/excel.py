"""Step 3 - write Excel.

Sheets
  About            how to read the workbook
  Catalog          one row per product, one typed column per spec (wide; for filtering)
                   every filled cell has a comment: datasheet + page + raw text
  Specs_Long       one row per value with full provenance (the audit trail / agent-friendly)
  Data_Dictionary  every column: meaning, unit, type, which datasheet label feeds it, coverage
  QA_Flags         conflicts and caveats the pipeline found in the source data
  Pipeline_Log     run info, parser cross-check, unmapped attributes
"""
from __future__ import annotations

from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .build import QAFlag
from .normalize import CatalogValue
from .schema import EXTRA_COLUMNS, GROUP_ORDER, SCHEMA

HEAD = PatternFill("solid", fgColor="1F2937")
GROUP_FILLS = {
    "Identity": "E0E7FF", "Commercial": "FCE7F3", "Compute": "DCFCE7", "Performance": "D1FAE5",
    "Memory": "E0F2FE", "Power": "FEF3C7", "Environment": "FFEDD5", "I/O": "F3E8FF",
    "Mechanical": "F1F5F9", "Compliance": "ECFCCB", "Provenance": "E5E7EB",
}
TYPE_ORDER = {"System-on-Module": 0, "Developer Kit": 1, "Board Kit": 2, "Edge AI System": 3}

DERIVED_COLUMNS = {
    "ai_tops_peak": ("Performance", "TOPS", "float", "Highest TOPS figure on the sheet (base or Super mode). Derived."),
    "module_in_catalog": ("Identity", "", "text", "For partner systems: module datasheet(s) in this catalog of the same family. Derived."),
}


def _columns() -> list[tuple[str, str, str, str, str, str]]:
    """(column, group, unit, kind, description, source label) in display order."""
    cols = []
    for label, f in SCHEMA.items():
        if f.kind == "range":
            cols += [(f"{f.column}_min", f.group, f.unit, "float", f"{f.description} - min", label),
                     (f"{f.column}_max", f.group, f.unit, "float", f"{f.description} - max", label)]
        elif f.kind == "dims":
            base = f.column.removesuffix("_mm")
            cols += [(f"{base}_{a}_mm", f.group, f.unit, "float", f"{f.description} - {n}", label)
                     for a, n in zip("lwh", ("length", "width", "height"))]
        else:
            cols.append((f.column, f.group, f.unit, f.kind, f.description, label))
    for name, f in EXTRA_COLUMNS.items():
        src = "(summary paragraph)" if f.group in ("Commercial", "Performance") or name in ("lifecycle_until", "summary") else "(file / title)"
        cols.append((name, f.group, f.unit, f.kind, f.description, src))
    for name, (g, u, k, d) in DERIVED_COLUMNS.items():
        cols.append((name, g, u, k, d, "(derived)"))
    # pin a few columns to the front, then group order
    front = ["product_id", "product_name", "manufacturer", "product_type", "platform", "module_family",
             "compute_module", "module_in_catalog", "lifecycle_status", "price_usd"]
    by_name = {c[0]: c for c in cols}
    rest = [c for c in cols if c[0] not in front]
    rest.sort(key=lambda c: GROUP_ORDER.index(c[1]))
    summary = [c for c in rest if c[0] == "summary"]
    rest = [c for c in rest if c[0] != "summary"]
    return [by_name[n] for n in front] + rest + summary


def _autosize(ws, max_width=60):
    for col in ws.columns:
        width = max((len(str(c.value)) if c.value is not None else 0) for c in col[:200])
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(10, width + 2), max_width)


def _header(ws, row: list[str]):
    ws.append(row)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD
        c.alignment = Alignment(vertical="top", wrap_text=True)


def write_workbook(path, products: dict[str, dict[str, CatalogValue]], all_values: list[CatalogValue],
                   flags: list[QAFlag], log: list[str], n_pdfs: int) -> None:
    wb = Workbook()
    cols = [c for c in _columns() if any(c[0] in p for p in products.values())]
    order = sorted(products, key=lambda pid: (
        TYPE_ORDER.get(products[pid].get("product_type").value if "product_type" in products[pid] else "", 9),
        -(products[pid]["ai_tops_peak"].value if "ai_tops_peak" in products[pid] else 0), pid))

    # ---- About
    about = wb.active
    about.title = "About"
    lines = [
        ("NVIDIA Marketplace - product catalog", True),
        (f"Built {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC from {n_pdfs} datasheet PDFs by catalog_pipeline (no LLM in the pipeline).", False),
        ("", False),
        ("Catalog: one row per product, one column per spec. Numbers are numbers (units in the header row 2), so you can filter and sort.", False),
        ("  Every filled cell carries a comment: datasheet file, page, and the raw text it was parsed from.", False),
        ("  Cell colour: white = from the spec table, yellow = from the summary paragraph, grey = derived by a rule.", False),
        ("Specs_Long: the same data, one row per value, with file + page + raw text. This is the audit trail.", False),
        ("Data_Dictionary: what each column means, its unit, and how many products have it.", False),
        ("QA_Flags: places where the source datasheets disagree with each other or need a caveat. Read before quoting numbers.", False),
        ("", False),
        ("Important caveats", True),
        ("  TOPS is not one unit: INT8 sparse vs dense vs FP4 (Thor). Compare TOPS only within the same basis.", False),
        ("  Modules list a TTP/junction limit, not an ambient operating range. Ambient range comes from the system/carrier.", False),
        ("  Empty cell = not stated on the datasheet. It does not mean 'No' or 0.", False),
    ]
    for text, bold in lines:
        about.append([text])
        about.cell(about.max_row, 1).font = Font(bold=bold, size=14 if bold and about.max_row == 1 else 11)
    about.column_dimensions["A"].width = 130

    # ---- Catalog (wide)
    ws = wb.create_sheet("Catalog")
    _header(ws, [c[0] for c in cols])
    ws.append([f"{c[1]}{' | ' + c[2] if c[2] else ''}" for c in cols])
    for i, c in enumerate(cols, start=1):
        cell = ws.cell(2, i)
        cell.font = Font(italic=True, size=9)
        cell.fill = PatternFill("solid", fgColor=GROUP_FILLS.get(c[1], "FFFFFF"))
    summary_fill = PatternFill("solid", fgColor="FEF9C3")
    derived_fill = PatternFill("solid", fgColor="E5E7EB")
    for pid in order:
        p = products[pid]
        ws.append([p[c[0]].value if c[0] in p else None for c in cols])
        r = ws.max_row
        for i, c in enumerate(cols, start=1):
            v = p.get(c[0])
            if v is None or c[0] in ("product_id", "source_file"):
                continue
            cell = ws.cell(r, i)
            where = f"{v.source_file}, page {v.page}" if v.page else v.source_file
            text = f"Source: {where}\nOrigin: {v.origin}\nRaw: {str(v.raw_value)[:200]}"
            cell.comment = Comment(text, "catalog_pipeline", width=320, height=110)
            if v.origin == "summary":
                cell.fill = summary_fill
            elif v.origin == "derived":
                cell.fill = derived_fill
    ws.freeze_panes = "C3"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{ws.max_row}"
    _autosize(ws, 28)
    ws.column_dimensions[get_column_letter(len(cols))].width = 80

    # ---- Specs_Long
    wl = wb.create_sheet("Specs_Long")
    _header(wl, ["product_id", "product_name", "group", "column", "value", "unit",
                 "datasheet_attribute", "raw_text", "source_file", "page", "origin", "method"])
    group_of = {c[0]: c[1] for c in _columns()}
    names = {pid: p["product_name"].value for pid, p in products.items()}
    for pid in order:
        for c in [c[0] for c in cols]:
            v = products[pid].get(c)
            if v is None or c in ("product_id", "product_name", "source_file", "summary"):
                continue
            wl.append([pid, names[pid], group_of.get(c, ""), c, v.value, v.unit, v.raw_attribute,
                       v.raw_value, v.source_file, v.page, v.origin, v.method])
    for v in all_values:  # anything that did not map to a column still gets recorded
        if v.column.startswith("unmapped:"):
            wl.append([v.product_id, names.get(v.product_id), "Unmapped", v.column, v.value, "", v.raw_attribute,
                       v.raw_value, v.source_file, v.page, v.origin, v.method])
    wl.freeze_panes = "A2"
    wl.auto_filter.ref = f"A1:L{wl.max_row}"
    _autosize(wl, 50)

    # ---- Data_Dictionary
    wd = wb.create_sheet("Data_Dictionary")
    _header(wd, ["column", "group", "unit", "type", "description", "datasheet label / source", "products_with_value", "coverage"])
    for c in cols:
        n = sum(1 for p in products.values() if c[0] in p)
        wd.append([c[0], c[1], c[2], c[3], c[4], c[5], n, f"{n}/{len(products)}"])
    wd.freeze_panes = "A2"
    _autosize(wd, 70)

    # ---- QA_Flags
    wq = wb.create_sheet("QA_Flags")
    _header(wq, ["product_id", "severity", "check", "detail"])
    sev = {"conflict": 0, "warning": 1, "info": 2}
    for f in sorted(flags, key=lambda f: (sev[f.severity], f.check, f.product_id)):
        wq.append([f.product_id, f.severity, f.check, f.detail])
    wq.freeze_panes = "A2"
    wq.auto_filter.ref = f"A1:D{wq.max_row}"
    _autosize(wq, 110)

    # ---- Pipeline_Log
    wg = wb.create_sheet("Pipeline_Log")
    _header(wg, ["message"])
    for line in log:
        wg.append([line])
    wg.column_dimensions["A"].width = 140

    wb.save(path)
