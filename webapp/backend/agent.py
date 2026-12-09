"""The product assistant: Claude + four tools over the catalog.

The model never sees the whole catalog. It asks for what it needs:
  list_columns   -> what can be filtered on (name, unit, meaning, coverage)
  search_products-> exact filtering in Python, with near misses
  get_products   -> full sourced specs for named products (+ QA flags)
  list_products  -> browse by type / text
Every value a tool returns carries its datasheet and page, so the answer can cite them.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Protocol

from .catalog import Catalog, FilterError

PROMPT_FILE = Path(__file__).with_name("system_prompt.md")
MAX_TOOL_ROUNDS = 6

TOOLS = [
    {
        "name": "list_columns",
        "description": "List every catalog column you can filter or read: name, unit, meaning, and how many of the 20 "
                       "products state it. Call this first when you are unsure of a column name.",
        "input_schema": {"type": "object", "properties": {
            "group": {"type": "string", "description": "Optional group, e.g. Performance, Power, Environment, I/O"}}},
    },
    {
        "name": "search_products",
        "description": "Find products that meet ALL filters, computed exactly in code. Also returns near misses "
                       "(products that fail exactly one filter, and why). Use for 'which product fits' questions. "
                       "Each returned value has its datasheet page.",
        "input_schema": {"type": "object", "required": ["filters"], "properties": {
            "filters": {"type": "array", "items": {"type": "object", "required": ["column", "op"], "properties": {
                "column": {"type": "string"},
                "op": {"type": "string", "enum": ["eq", "ne", "gt", "gte", "lt", "lte", "contains", "is_set", "not_set"]},
                "value": {}}}},
            "type": {"type": "string", "enum": ["module", "kit", "system"],
                     "description": "Optional: restrict to modules, kits, or partner systems"},
            "return_columns": {"type": "array", "items": {"type": "string"},
                               "description": "Extra columns to include for each product"}}},
    },
    {
        "name": "get_products",
        "description": "Full sourced specs for one or more products by id, plus any data-quality flags. "
                       "Use for look-ups and comparisons.",
        "input_schema": {"type": "object", "required": ["ids"], "properties": {
            "ids": {"type": "array", "items": {"type": "string"}},
            "columns": {"type": "array", "items": {"type": "string"},
                        "description": "Optional: only these columns"}}},
    },
    {
        "name": "list_products",
        "description": "List product ids with a one-line summary. Use to find the id of a product the user names.",
        "input_schema": {"type": "object", "properties": {
            "type": {"type": "string", "enum": ["module", "kit", "system"]},
            "query": {"type": "string", "description": "Text to match, e.g. 'Orin NX' or 'Vecow'"}}},
    },
]


class LLMClient(Protocol):  # the slice of anthropic.Anthropic we use (lets tests inject a fake)
    messages: Any


def run_tool(catalog: Catalog, name: str, args: dict[str, Any]) -> Any:
    try:
        if name == "list_columns":
            g = args.get("group")
            return [d for d in catalog.dictionary if not g or d["group"].lower() == g.lower()]
        if name == "search_products":
            return catalog.search(args.get("filters", []), args.get("type"), True, args.get("return_columns"))
        if name == "get_products":
            out = []
            for pid in args.get("ids", []):
                try:
                    out.append(catalog.detail(pid, args.get("columns")))
                except KeyError:
                    out.append({"id": pid, "error": "unknown product id; call list_products"})
            return out
        if name == "list_products":
            return catalog.list(args.get("type"), args.get("query"))
        return {"error": f"unknown tool {name}"}
    except FilterError as e:
        return {"error": str(e)}


def _sources(result: Any, acc: set[tuple[str, int]]) -> None:
    """Collect (datasheet, page) pairs from a tool result for the UI's source list."""
    if isinstance(result, dict):
        if "datasheet" in result and "specs" in result:
            for s in result["specs"].values():
                if s.get("page"):
                    acc.add((result["datasheet"], s["page"]))
        for v in result.values():
            _sources(v, acc)
    elif isinstance(result, list):
        for v in result:
            _sources(v, acc)


class Agent:
    def __init__(self, catalog: Catalog, client: LLMClient | None = None, model: str | None = None):
        self.catalog = catalog
        self.client = client
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.system = PROMPT_FILE.read_text()

    def ready(self) -> bool:
        return self.client is not None

    def answer(self, history: list[dict[str, str]]) -> dict[str, Any]:
        if not self.client:
            raise RuntimeError("No ANTHROPIC_API_KEY configured")
        messages: list[dict[str, Any]] = [{"role": m["role"], "content": m["content"]} for m in history]
        trace, sources = [], set()
        for _ in range(MAX_TOOL_ROUNDS + 1):
            resp = self.client.messages.create(model=self.model, max_tokens=1600, system=self.system,
                                               tools=TOOLS, messages=messages)
            if resp.stop_reason != "tool_use":
                text = "".join(b.text for b in resp.content if b.type == "text").strip()
                return {"answer": text, "tool_calls": trace,
                        "sources": [{"datasheet": d, "page": p} for d, p in sorted(sources)]}
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for block in resp.content:
                if block.type != "tool_use":
                    continue
                result = run_tool(self.catalog, block.name, block.input)
                _sources(result, sources)
                trace.append({"tool": block.name, "input": block.input})
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(result, ensure_ascii=False)})
            messages.append({"role": "user", "content": results})
        return {"answer": "I couldn't finish that lookup. Please rephrase or narrow the question.",
                "tool_calls": trace, "sources": []}
