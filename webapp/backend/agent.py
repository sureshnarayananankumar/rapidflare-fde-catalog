"""The product assistant: Claude + four tools over the catalog.

The model never sees the whole catalog. It asks for what it needs:
  list_columns   -> what can be filtered on (name, unit, meaning, coverage)
  search_products-> exact filtering in Python, with near misses
  get_products   -> full sourced specs for named products (+ QA flags)
  list_products  -> browse by type / text
Every value a tool returns carries its datasheet and page, so the answer can cite them.

Two kinds of LLM backends, picked by which key is set (see providers.py):
  anthropic  - Claude, native tool use
  openai     - any OpenAI-compatible API: Groq (free tier), Google Gemini (free tier), OpenAI, ...
"""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Callable
from pathlib import Path
from typing import Any, Protocol

from .catalog import Catalog, FilterError

PROMPT_FILE = Path(__file__).with_name("system_prompt.md")
log = logging.getLogger("assistant")
MAX_TOOL_ROUNDS = 6
MAX_RATE_LIMIT_WAITS = 2      # free tiers: wait out a 429 at most twice per model call
MAX_RATE_LIMIT_SECONDS = 40   # ... and never longer than this in one wait

STEP_LABELS = {
    "list_products": "Finding the products you mentioned",
    "get_products": "Reading datasheet specs",
    "search_products": "Filtering all 20 products",
    "list_columns": "Checking which specs exist",
}
Step = Callable[[dict[str, Any]], None]


def _noop(_: dict[str, Any]) -> None:
    pass

TOOLS = [
    {
        "name": "list_columns",
        "description": "Meaning and coverage of catalog columns. The column names are already listed in your "
                       "instructions; call this only if a column's meaning is unclear. Pass a group to keep it short.",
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


def _nullable_optionals(schema: dict[str, Any]) -> dict[str, Any]:
    """OpenAI-compatible providers (Groq) validate tool arguments strictly, and models often send null for an
    optional field. Allow null on every optional property."""
    out = json.loads(json.dumps(schema))
    required = set(out.get("required", []))
    for name, prop in out.get("properties", {}).items():
        if name in required or "type" not in prop:
            continue
        types = prop["type"] if isinstance(prop["type"], list) else [prop["type"]]
        prop["type"] = types + ["null"]
        if "enum" in prop:
            prop["enum"] = prop["enum"] + [None]
    return out


OPENAI_TOOLS = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                "parameters": _nullable_optionals(t["input_schema"])}} for t in TOOLS]


class LLMClient(Protocol):  # anthropic.Anthropic or openai.OpenAI (tests inject fakes)
    ...


def run_tool(catalog: Catalog, name: str, args: dict[str, Any]) -> Any:
    try:
        if name == "list_columns":  # compact: small free-tier models have tight token-per-minute limits
            g = args.get("group")
            return [{"column": d["column"], "unit": d["unit"], "about": d["description"][:70],
                     "stated_for": f'{d["products_with_value"]}/20'}
                    for d in catalog.dictionary if not g or d["group"].lower() == g.lower()]
        if name == "search_products":  # always fetch the columns that get a "not stated" marker
            extra = list(args.get("return_columns") or []) + list(ALWAYS_EXPLICIT) + ["ai_tops"]
            return catalog.search(args.get("filters", []), args.get("type"), True, extra)
        if name == "get_products":
            cols = args.get("columns")
            if cols:
                cols = list(cols) + [c for c in ALWAYS_EXPLICIT if c not in cols] + ["ai_tops"]
            out = []
            for pid in args.get("ids", []):
                try:
                    out.append(catalog.detail(pid, cols))
                except KeyError:
                    out.append({"id": pid, "error": "unknown product id; call list_products"})
            return out
        if name == "list_products":
            return [{"id": p["id"], "name": p.get("product_name"), "type": p.get("product_type")}
                    for p in catalog.list(args.get("type"), args.get("query"))]
        return {"error": f"unknown tool {name}"}
    except FilterError as e:
        return {"error": str(e)}


# column -> only add the "not stated" marker when this other column is present (None = always)
ALWAYS_EXPLICIT = {"lifecycle_status": None, "ai_tops_basis": "ai_tops", "price_usd": None,
                   "memory_type": "memory_gb"}


def _compact(result: Any) -> Any:
    """What the model sees: each spec as 'value unit (p.N)' instead of a dict. ~3x fewer tokens, same facts.
    The full result is still used for the UI's source list."""
    if isinstance(result, dict):
        if "specs" in result and "datasheet" in result:
            out = {"id": result["id"], "datasheet": result["datasheet"].removesuffix("_datasheet.pdf")}
            for col, sp in result["specs"].items():
                unit = f' {sp["unit"]}' if sp.get("unit") else ""
                where = f'p.{sp["page"]}' if sp.get("page") else "derived"
                out[col] = f'{sp["value"]}{unit} ({where})'
            # Say "not stated" out loud for the facts models like to invent.
            specs = result["specs"]
            for col, when in ALWAYS_EXPLICIT.items():
                if col not in specs and (when is None or when in specs):
                    out[col] = "NOT STATED on the datasheet - do not guess"
            if result.get("qa_flags"):  # plain-language name: models repeat key names to users
                out["datasheet_caveats"] = [f["detail"] for f in result["qa_flags"]]
            if result.get("failed_filter"):
                ff = result["failed_filter"]
                actual = "not stated on the datasheet" if ff.get("actual") is None else ff["actual"]
                out["why_not"] = f'{ff["column"]} is {actual}'
            return out
        if "matches" in result and "near_misses" in result:  # search result: spell out what to tell the user
            out = {k: _compact(v) for k, v in result.items()}
            out["tell_the_user_about_these_close_alternatives"] = [
                f'{n["specs"].get("product_name", {}).get("value", n["id"])}: '
                f'{n["failed_filter"]["column"]} is '
                f'{"not stated" if n["failed_filter"].get("actual") is None else n["failed_filter"]["actual"]}'
                for n in result["near_misses"]]
            return out
        return {k: _compact(v) for k, v in result.items()}
    if isinstance(result, list):
        return [_compact(v) for v in result]
    return result


def column_index(catalog: Catalog) -> str:
    """One line per group: the column names the model can filter on. Goes into the system prompt."""
    groups: dict[str, list[str]] = {}
    for d in catalog.dictionary:
        col = d["column"]
        if col in ("product_id", "summary", "source_file", "product_name"):
            continue
        vals = sorted({str(catalog.value(p, col)) for p in catalog.products if catalog.value(p, col) is not None})
        if d["type"] == "bool":
            hint = "yes/no: use true or false"
        elif d["type"] in ("text", "list") and len(vals) <= 6:
            hint = "values: " + " | ".join(vals)
        else:
            hint = d["unit"] or d["type"]
        groups.setdefault(d["group"], []).append(f"{col} ({hint})")
    return "\n".join(f"- {g}: " + ", ".join(cols) for g, cols in groups.items())


def _tool_step(name: str, args: dict[str, Any]) -> dict[str, Any]:
    label = STEP_LABELS.get(name, "Looking it up")
    if name == "get_products" and args.get("ids"):
        n = len(args["ids"])
        label = f"Reading {n} datasheet{'s' if n > 1 else ''}"
    if name == "search_products" and args.get("filters"):
        label = f"Filtering all 20 products on {len(args['filters'])} requirements"
    return {"type": "tool", "tool": name, "label": label}


def _retry_after(e: Exception) -> int:
    """Seconds to wait, from the provider's Retry-After header (capped); 10 s if absent."""
    try:
        v = float(getattr(e, "response").headers.get("retry-after"))
    except Exception:
        v = 10
    return int(max(1, min(v + 1, MAX_RATE_LIMIT_SECONDS)))


def _near_misses(name: str, result: Any, acc: dict[str, dict[str, Any]]) -> None:
    """From a search result, keep each close alternative and the one requirement it fails (exact, from code)."""
    if name != "search_products" or not isinstance(result, dict):
        return
    acc.clear()  # only the latest search counts: earlier ones may have used filters the model then corrected
    for n in result.get("near_misses", []):
        ff = n["failed_filter"]
        name_ = n["specs"].get("product_name", {}).get("value", n["id"])
        actual = ff.get("actual")
        acc.setdefault(n["id"], {
            "id": n["id"], "name": name_, "requirement": ff["column"],
            "wanted": f'{ff["op"]} {ff.get("value")}', "actual": "not stated" if actual is None else actual,
            "page": n["specs"].get(ff["column"], {}).get("page")})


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
    def __init__(self, catalog: Catalog, client: LLMClient | None = None, model: str | None = None,
                 kind: str = "anthropic", provider: str | None = None, fallback_models: list[str] | None = None):
        self.catalog = catalog
        self.client = client
        self.kind = kind                      # "anthropic" | "openai"
        self.provider = provider or kind      # display name, e.g. "groq"
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.fallback_models = list(fallback_models or [])
        self.system = PROMPT_FILE.read_text() + "\n## Columns you can filter and read\n" + column_index(catalog) + "\n"

    def ready(self) -> bool:
        return self.client is not None

    def answer(self, history: list[dict[str, str]], on_step: Step = _noop) -> dict[str, Any]:
        """on_step receives progress events for the UI: thinking / tool / waiting."""
        if not self.client:
            raise RuntimeError("No LLM API key configured")
        if self.kind == "openai":
            return self._answer_openai(history, on_step)
        messages: list[dict[str, Any]] = [{"role": m["role"], "content": m["content"]} for m in history]
        trace, sources, near = [], set(), {}
        for rnd in range(MAX_TOOL_ROUNDS + 1):
            on_step({"type": "thinking", "label": "Writing the answer" if rnd else "Reading your question"})
            resp = self.client.messages.create(model=self.model, max_tokens=1600, system=self.system,
                                               tools=TOOLS, messages=messages)
            if resp.stop_reason != "tool_use":
                text = "".join(b.text for b in resp.content if b.type == "text").strip()
                return {"answer": text, "tool_calls": trace, "close_alternatives": list(near.values()),
                        "sources": [{"datasheet": d, "page": p} for d, p in sorted(sources)]}
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for block in resp.content:
                if block.type != "tool_use":
                    continue
                on_step(_tool_step(block.name, block.input))
                result = run_tool(self.catalog, block.name, block.input)
                _sources(result, sources)
                _near_misses(block.name, result, near)
                trace.append({"tool": block.name, "input": block.input})
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(_compact(result), ensure_ascii=False)})
            messages.append({"role": "user", "content": results})
        return {"answer": "I couldn't finish that lookup. Please rephrase or narrow the question.",
                "tool_calls": trace, "sources": []}

    def _answer_openai(self, history: list[dict[str, str]], on_step: Step = _noop) -> dict[str, Any]:
        """Same loop for OpenAI-compatible APIs (Groq, Gemini, OpenAI...)."""
        messages: list[dict[str, Any]] = [{"role": "system", "content": self.system}]
        messages += [{"role": m["role"], "content": m["content"]} for m in history]
        trace, sources, near = [], set(), {}
        for rnd in range(MAX_TOOL_ROUNDS + 1):
            on_step({"type": "thinking", "label": "Writing the answer" if rnd else "Reading your question"})
            resp = self._create_with_fallback(messages, on_step)
            msg = resp.choices[0].message
            calls = msg.tool_calls or []
            if not calls:
                return {"answer": (msg.content or "").strip(), "tool_calls": trace, "close_alternatives": list(near.values()),
                        "sources": [{"datasheet": d, "page": p} for d, p in sorted(sources)]}
            messages.append({"role": "assistant", "content": msg.content or "",
                             "tool_calls": [{"id": c.id, "type": "function",
                                             "function": {"name": c.function.name,
                                                          "arguments": c.function.arguments}} for c in calls]})
            for c in calls:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                on_step(_tool_step(c.function.name, args))
                result = run_tool(self.catalog, c.function.name, args)
                _sources(result, sources)
                _near_misses(c.function.name, result, near)
                trace.append({"tool": c.function.name, "input": args})
                messages.append({"role": "tool", "tool_call_id": c.id,
                                 "content": json.dumps(_compact(result), ensure_ascii=False)})
        return {"answer": "I couldn't finish that lookup. Please rephrase or narrow the question.",
                "tool_calls": trace, "sources": []}

    def _create_with_fallback(self, messages: list[dict[str, Any]], on_step: Step = _noop):
        """Call the current model; if the key may not use it (404 / model not found), move to the next one
        and remember the choice for later requests."""
        retried, waits = False, 0
        while True:
            try:
                return self.client.chat.completions.create(model=self.model, messages=messages, tools=OPENAI_TOOLS,
                                                           tool_choice="auto", temperature=0.2, max_tokens=1200)
            except Exception as e:  # openai.NotFoundError, or a 400 naming the model
                status = getattr(e, "status_code", None)
                text = str(e).lower()
                if status == 429 and waits < MAX_RATE_LIMIT_WAITS:
                    waits += 1
                    secs = _retry_after(e)
                    log.info("rate limited; waiting %ss (%s/%s)", secs, waits, MAX_RATE_LIMIT_WAITS)
                    on_step({"type": "waiting", "seconds": secs,
                             "label": "The free AI tier is busy. Waiting for a free slot"})
                    time.sleep(secs)
                    continue
                if status == 400 and "tool call validation failed" in text and not retried:
                    retried = True  # the model wrote bad tool arguments: ask once more
                    log.warning("tool call rejected by provider; retrying once")
                    continue
                model_problem = status == 404 or (status == 400 and "model" in text and "tool call" not in text)
                if not (model_problem and self.fallback_models):
                    raise
                log.warning("model %s unavailable (%s); trying %s", self.model, status, self.fallback_models[0])
                self.model = self.fallback_models.pop(0)
