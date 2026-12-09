"""Step 2 - extract specs: turn raw strings into typed, unit-consistent values.

Every parsed value is a CatalogValue that remembers where it came from
(file, page, raw attribute, raw text, and whether it came from the spec
table, the summary paragraph, or was derived by a rule).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import RawDocument
from .schema import SCHEMA, Field

NUM = r"-?\d[\d,]*(?:\.\d+)?"
DASH = r"\s*[–—-]\s*"  # en dash, em dash or hyphen


@dataclass
class CatalogValue:
    product_id: str
    column: str
    value: object
    unit: str
    raw_attribute: str
    raw_value: str
    source_file: str
    page: int | None
    origin: str  # "spec table" | "summary" | "derived"
    method: str = ""


class ParseError(ValueError):
    pass


def _num(text: str) -> float:
    m = re.search(NUM, text)
    if not m:
        raise ParseError(f"no number in {text!r}")
    return float(m.group().replace(",", ""))


def _int_or_float(x: float) -> int | float:
    if not isinstance(x, (int, float)):
        return x
    return int(x) if float(x).is_integer() else x


def parse(field: Field, raw: str) -> dict[str, object]:
    """Return {column: value}. A range or dims field yields several columns."""
    k, col = field.kind, field.column
    if k == "text":
        return {col: raw}
    if k == "list":
        return {col: "; ".join(p.strip() for p in raw.split(",") if p.strip())}
    if k == "bool":
        low = raw.strip().lower()
        if low in ("yes", "true", "y"):
            return {col: True}
        if low in ("no", "false", "n"):
            return {col: False}
        raise ParseError(f"not a yes/no: {raw!r}")
    if k in ("int", "float", "temp", "weight"):
        v = _num(raw)
        return {col: int(v) if k == "int" else _int_or_float(v)}
    if k == "gbe":
        return {col: _int_or_float(_num(raw))}
    if k == "range":
        m = re.search(f"({NUM}){DASH}({NUM})", raw)
        if m:
            lo, hi = (float(g.replace(",", "")) for g in m.groups())
        else:  # single value, e.g. "30 W"
            lo = hi = _num(raw)
        return {f"{col}_min": _int_or_float(lo), f"{col}_max": _int_or_float(hi)}
    if k == "dims":
        parts = re.findall(NUM, raw)
        if len(parts) != 3:
            raise ParseError(f"expected L x W x H in {raw!r}")
        base = col.removesuffix("_mm")
        return {f"{base}_{a}_mm": _int_or_float(float(p.replace(",", ""))) for a, p in zip("lwh", parts)}
    raise ParseError(f"unknown kind {k}")


def product_id_from_file(name: str) -> str:
    return re.sub(r"_datasheet\.pdf$", "", name, flags=re.I)


def normalize_document(doc: RawDocument) -> tuple[list[CatalogValue], list[str]]:
    pid = product_id_from_file(doc.source_file)
    values: list[CatalogValue] = []
    issues: list[str] = []

    def add(col, val, unit, attr, raw, page, origin, method=""):
        values.append(CatalogValue(pid, col, val, unit, attr, raw, doc.source_file, page, origin, method))

    add("product_id", pid, "", "(file name)", doc.source_file, None, "derived", "file name")
    add("product_name", doc.title, "", "(title)", doc.title, 1, "spec table", "first line of page 1")
    add("summary", doc.summary, "", "(summary)", doc.summary, doc.summary_page, "summary", "text before 'Specifications'")
    add("source_file", doc.source_file, "", "(file name)", doc.source_file, None, "derived", "file name")

    for spec in doc.specs:
        field = SCHEMA.get(spec.attribute)
        if field is None:
            issues.append(f"{doc.source_file} p{spec.page}: unmapped attribute '{spec.attribute}' = '{spec.value}' (kept in Specs_Long only)")
            add(f"unmapped:{spec.attribute}", spec.value, "", spec.attribute, spec.value, spec.page, "spec table", spec.method)
            continue
        try:
            parsed = parse(field, spec.value)
        except ParseError as e:
            issues.append(f"{doc.source_file} p{spec.page}: could not parse '{spec.attribute}': {e}")
            continue
        for col, val in parsed.items():
            add(col, val, field.unit, spec.attribute, spec.value, spec.page, "spec table", spec.method)

    values.extend(summary_facts(pid, doc))
    return values, issues


# --- Facts that only appear in the summary paragraph -----------------------
# Plain regex rules. Each one is narrow on purpose: it is better to miss a fact
# than to invent one. The summary is free text, so this is the first place
# an LLM-assisted extractor would pay off (see README).

SUMMARY_RULES = [
    # (column, unit, regex, converter)
    ("price_usd", "USD", re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)"), lambda m: _num(m.group(1))),
    ("lifecycle_until", "year", re.compile(r"lifecycle\s*\(until\s*(\d{4})\)", re.I), lambda m: int(m.group(1))),
    ("fp16_tflops", "TFLOPS", re.compile(rf"({NUM})\s*(GFLOPS|TFLOPS)\s*FP16"),
     lambda m: round(_num(m.group(1)) / (1000 if m.group(2) == "GFLOPS" else 1), 3)),
    ("pcie_gen", "gen", re.compile(r"PCIe\s*Gen\s*(\d)", re.I), lambda m: int(m.group(1))),
    ("ai_tops_basis", "", re.compile(r"\b(INT8)\s+TOPS\s*\((sparse|dense)\)", re.I),
     lambda m: f"{m.group(1).upper()} TOPS ({m.group(2).lower()})"),
    ("power_w_max", "W", re.compile(rf"up to\s*({NUM})\s*W\s*without dGPU", re.I), lambda m: _num(m.group(1))),
]


def summary_facts(pid: str, doc: RawDocument) -> list[CatalogValue]:
    out = []
    for col, unit, rx, conv in SUMMARY_RULES:
        m = rx.search(doc.summary)
        if m:
            out.append(CatalogValue(pid, col, _int_or_float(conv(m)), unit, "(summary)", m.group(0),
                                    doc.source_file, doc.summary_page, "summary", f"regex: {col}"))
    return out
