"""Turn the pipeline output into the compact JSON the demo agent reads.

Each spec is [value, page] ('derived' when a rule produced it), plus units and the
QA flags the agent must mention. Runs after the pipeline; no LLM involved.
"""
import json
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
products = json.loads((ROOT / "catalog/catalog.json").read_text())
wb = openpyxl.load_workbook(ROOT / "catalog/nvidia_marketplace_catalog.xlsx", read_only=True)
units = {r[0]: r[2] for r in wb["Data_Dictionary"].iter_rows(min_row=2, values_only=True) if r[2]}
flags = [dict(zip(["product_id", "severity", "check", "detail"], r))
         for r in wb["QA_Flags"].iter_rows(min_row=2, values_only=True)
         if r[1] != "info" or r[2] == "different module SKU"]

out = []
for p in products:
    specs = {c: [v["value"], v["page"] or "derived"] for c, v in p.items() if c not in ("product_id", "source_file")}
    out.append({"id": p["product_id"]["value"], "file": p["source_file"]["value"], "specs": specs})

data = {"units": units, "products": out, "qa_flags": flags}
(Path(__file__).parent / "agent_catalog.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
print(f"agent_catalog.json: {len(out)} products, {len(flags)} flags")
