"""Assemble products from values, add derived fields, run quality checks."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

from .normalize import CatalogValue


@dataclass
class QAFlag:
    product_id: str
    severity: str  # "conflict" | "warning" | "info"
    check: str
    detail: str


def merge(values: list[CatalogValue]) -> tuple[dict[str, dict[str, CatalogValue]], list[QAFlag]]:
    """One value per (product, column). Spec table beats summary; a summary
    value is only used to fill a gap. Disagreements become QA flags."""
    products: dict[str, dict[str, CatalogValue]] = defaultdict(dict)
    flags: list[QAFlag] = []
    rank = {"spec table": 0, "summary": 1, "derived": 2}
    for v in sorted(values, key=lambda v: rank[v.origin]):
        cur = products[v.product_id].get(v.column)
        if cur is None:
            products[v.product_id][v.column] = v
        elif cur.value != v.value and v.origin == "summary" and str(v.value).rstrip(")") not in str(cur.value):
            flags.append(QAFlag(v.product_id, "warning", "summary vs table",
                                f"{v.column}: table says {cur.value!r} (p{cur.page}), summary says {v.raw_value!r}; kept table value"))
    return dict(products), flags


def _derive(pid: str, p: dict[str, CatalogValue], col: str, val, how: str, unit: str = "") -> None:
    src = p["source_file"].value
    p[col] = CatalogValue(pid, col, val, unit, "(derived)", how, src, None, "derived", how)


def add_derived(products: dict[str, dict[str, CatalogValue]]) -> None:
    get = lambda p, c: p[c].value if c in p else None

    for pid, p in products.items():
        if "product_type" not in p and "manufacturer" in p:
            _derive(pid, p, "product_type", "Edge AI System",
                    "No Device Type on sheet; has Manufacturer + I/O block -> partner edge AI system")
        if "manufacturer" not in p and str(get(p, "platform") or "").startswith("NVIDIA"):
            _derive(pid, p, "manufacturer", "NVIDIA", "No Manufacturer row; NVIDIA platform first-party sheet")
        tops = [t for t in (get(p, "ai_tops"), get(p, "ai_tops_super")) if t is not None]
        if tops:
            _derive(pid, p, "ai_tops_peak", max(tops), "max(ai_tops, ai_tops_super)", "TOPS")

    # Link partner systems to the module datasheet(s) in this catalog.
    modules = {pid: p for pid, p in products.items() if get(p, "product_type") == "System-on-Module"}
    for pid, p in products.items():
        if get(p, "product_type") != "Edge AI System":
            continue
        fam, sku = get(p, "module_family"), get(p, "compute_module")
        matches = [mid for mid, m in modules.items() if get(m, "module_family") == fam]
        exact = [mid for mid in matches if sku and get(modules[mid], "product_name") == sku]
        if exact:
            _derive(pid, p, "module_in_catalog", "; ".join(exact), f"module datasheet with product name = {sku}")
        elif matches:
            _derive(pid, p, "module_in_catalog", "; ".join(sorted(matches)) + " (same family, not same SKU)",
                    f"module datasheets whose family = {fam}; exact SKU {sku or 'not stated'} not in catalog")


def _family_module(products, fam):
    return [(pid, p) for pid, p in products.items()
            if p.get("product_type") and p["product_type"].value == "System-on-Module"
            and p.get("module_family") and p["module_family"].value == fam]


def quality_checks(products: dict[str, dict[str, CatalogValue]]) -> list[QAFlag]:
    flags: list[QAFlag] = []
    get = lambda p, c: p[c].value if c in p else None

    for pid, p in products.items():
        ptype = get(p, "product_type")
        # 1. TOPS without a stated basis -> numbers are not comparable across products
        if get(p, "ai_tops") is not None and not get(p, "ai_tops_basis"):
            flags.append(QAFlag(pid, "info", "TOPS basis missing",
                                f"ai_tops={get(p, 'ai_tops')} but the sheet does not say INT8 sparse/dense"))
        # 2. Products with no TOPS figure at all
        if get(p, "ai_tops") is None and get(p, "ai_tops_super") is None:
            alt = "fp4_tflops" if get(p, "fp4_tflops") else "fp32_tflops" if get(p, "fp32_tflops") else None
            flags.append(QAFlag(pid, "info", "no TOPS figure",
                                f"no Max AI Performance row; only {alt}={get(p, alt)}" if alt else "no AI performance figure"))
        # 3. Modules have junction/TTP limits, not an ambient operating range
        if ptype == "System-on-Module" and get(p, "op_temp_max_c") is None:
            flags.append(QAFlag(pid, "info", "no ambient temp",
                                "module lists TTP/junction limit only; ambient range depends on the carrier/system"))
        # 4. Shock and vibration given the same value (likely copy/paste on the sheet)
        if get(p, "shock_rating") and get(p, "shock_rating") == get(p, "vibration_rating"):
            flags.append(QAFlag(pid, "warning", "shock == vibration",
                                f"both are '{get(p, 'shock_rating')}'; shock is normally IEC/EN 60068-2-27 alone"))
        # 5. Dev kit lists a module connector as its form factor
        if ptype == "Developer Kit" and "pin" in str(get(p, "form_factor") or ""):
            flags.append(QAFlag(pid, "info", "kit form factor",
                                f"form_factor '{get(p, 'form_factor')}' describes the module inside the kit, not the kit"))
        # 6. Partner system vs module datasheet of the same family
        if ptype == "Edge AI System":
            fam = get(p, "module_family")
            sku = get(p, "compute_module")
            for mid, m in _family_module(products, fam):
                same_sku = sku is not None and sku == get(m, "product_name")
                diffs = [(col, get(p, col), get(m, col)) for col in ("ai_tops", "fp32_tflops", "memory_gb")
                         if get(p, col) is not None and get(m, col) is not None and get(p, col) != get(m, col)]
                if not diffs:
                    continue
                detail = ", ".join(f"{c}: system {a} vs module {b}" for c, a, b in diffs)
                if same_sku:
                    flags.append(QAFlag(pid, "conflict", "system vs module",
                                        f"system names module '{sku}' but {detail} (module sheet {mid}). Confirm with vendor."))
                else:
                    why = f"system uses '{sku}'" if sku else "system does not name the exact SKU"
                    flags.append(QAFlag(pid, "info", "different module SKU",
                                        f"{why}; catalog only has {mid}. {detail}. Expected for a smaller variant."))
            if not _family_module(products, fam):
                flags.append(QAFlag(pid, "info", "module not in catalog",
                                    f"built on {fam} but no module datasheet for that family was supplied"))
        # 7. Summary numbers that disagree with the table (TOPS, memory, CPU cores)
        s = get(p, "summary") or ""
        for m in re.finditer(r"(\d[\d,]*)\s*(?:INT8\s*)?TOPS", s):
            n = float(m.group(1).replace(",", ""))
            known = {get(p, "ai_tops"), get(p, "ai_tops_super")}
            if known - {None} and n not in known:
                flags.append(QAFlag(pid, "warning", "summary vs table",
                                    f"summary says {m.group(0)}, table has {sorted(k for k in known if k)}"))
        for m in re.finditer(r"(\d+)\s*GB\s*LPDDR", s):
            if get(p, "memory_gb") is not None and float(m.group(1)) != get(p, "memory_gb"):
                flags.append(QAFlag(pid, "warning", "summary vs table",
                                    f"summary says {m.group(0)}, table memory_gb={get(p, 'memory_gb')}"))
    return flags
