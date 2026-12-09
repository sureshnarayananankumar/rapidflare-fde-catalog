"""Read-only access to the pipeline's output (catalog/*.json).

Everything the API and the agent know comes from here. Filtering is plain Python, so
"which products have >= 8 GB and CAN?" is exact and repeatable; the LLM only decides
which filters to apply and how to explain the result.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

OPS = {"eq", "ne", "gt", "gte", "lt", "lte", "contains", "is_set", "not_set"}
TYPE_GROUPS = {
    "module": {"System-on-Module"},
    "kit": {"Developer Kit", "Board Kit"},
    "system": {"Edge AI System"},
}
SUMMARY_COLS = ["product_name", "manufacturer", "product_type", "module_family", "lifecycle_status",
                "ai_tops_peak", "fp4_tflops", "memory_gb", "power_w_min", "power_w_max"]


class FilterError(ValueError):
    pass


@dataclass
class Catalog:
    products: dict[str, dict[str, dict[str, Any]]]  # id -> column -> {value, unit, source, page, origin}
    dictionary: list[dict[str, Any]]
    qa_flags: list[dict[str, Any]]

    @classmethod
    def load(cls, folder: Path) -> "Catalog":
        rows = json.loads((folder / "catalog.json").read_text())
        products = {r["product_id"]["value"]: r for r in rows}
        return cls(products,
                   json.loads((folder / "data_dictionary.json").read_text()),
                   json.loads((folder / "qa_flags.json").read_text()))

    # ---------- helpers
    @property
    def columns(self) -> set[str]:
        return {d["column"] for d in self.dictionary}

    def value(self, pid: str, col: str):
        cell = self.products[pid].get(col)
        return None if cell is None else cell["value"]

    def summary(self, pid: str) -> dict[str, Any]:
        out = {"id": pid}
        out.update({c: self.value(pid, c) for c in SUMMARY_COLS if self.value(pid, c) is not None})
        return out

    def detail(self, pid: str, columns: list[str] | None = None) -> dict[str, Any]:
        if pid not in self.products:
            raise KeyError(pid)
        p = self.products[pid]
        cols = [c for c in (columns or p.keys()) if c in p and c not in ("product_id",)]
        return {
            "id": pid,
            "datasheet": p["source_file"]["value"],
            "specs": {c: {"value": p[c]["value"], "unit": p[c]["unit"] or None,
                          "page": p[c]["page"], "origin": p[c]["origin"]} for c in cols if c != "source_file"},
            "qa_flags": [f for f in self.qa_flags if f["product_id"] == pid and f["severity"] != "info"
                         or f["product_id"] == pid and f["check"] == "different module SKU"],
        }

    # ---------- listing and filtering
    def list(self, type_group: str | None = None, q: str | None = None) -> list[dict[str, Any]]:
        ids = sorted(self.products)
        if type_group:
            allowed = TYPE_GROUPS.get(type_group)
            if allowed is None:
                raise FilterError(f"type must be one of {sorted(TYPE_GROUPS)}")
            ids = [i for i in ids if self.value(i, "product_type") in allowed]
        if q:
            ql = q.lower()
            ids = [i for i in ids if ql in json.dumps(self.products[i]).lower()]
        return [self.summary(i) for i in ids]

    def _check(self, pid: str, f: dict[str, Any]) -> bool:
        col, op, want = f.get("column"), f.get("op"), f.get("value")
        if col not in self.columns:
            raise FilterError(f"unknown column '{col}'. Call list_columns to see valid names.")
        if op not in OPS:
            raise FilterError(f"unknown op '{op}'. Use one of {sorted(OPS)}.")
        have = self.value(pid, col)
        if op == "is_set":
            return have is not None
        if op == "not_set":
            return have is None
        if have is None:  # not stated never matches a comparison
            return False
        if op == "contains":
            return str(want).lower() in str(have).lower()
        if op in ("eq", "ne"):
            if isinstance(want, bool) and isinstance(have, str):  # "cellular eq true" = has any cellular
                same = want
            else:
                same = str(have).lower() == str(want).lower() if isinstance(have, str) else have == want
            return same if op == "eq" else not same
        try:
            a, b = float(have), float(want)
        except (TypeError, ValueError):
            raise FilterError(f"'{op}' needs a number; column '{col}' holds {have!r}")
        return {"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[op]

    def search(self, filters: list[dict[str, Any]], type_group: str | None = None,
               include_near_misses: bool = True, return_columns: list[str] | None = None) -> dict[str, Any]:
        """Products that pass every filter, plus near misses (fail exactly one)."""
        pool = [p["id"] for p in self.list(type_group)]
        cols = list(dict.fromkeys(["product_name", "lifecycle_status"] + [f["column"] for f in filters]
                                  + (return_columns or [])))
        matches, near = [], []
        for pid in pool:
            failed = [f for f in filters if not self._check(pid, f)]
            row = self.detail(pid, cols)
            if not failed:
                matches.append(row)
            elif len(failed) == 1 and include_near_misses:
                f = failed[0]
                row["failed_filter"] = {**f, "actual": self.value(pid, f["column"])}
                near.append(row)
        return {"filters": filters, "type": type_group, "match_count": len(matches),
                "matches": matches, "near_misses": near,
                "note": "A value of null means the datasheet does not state it. It never matches a comparison."}
