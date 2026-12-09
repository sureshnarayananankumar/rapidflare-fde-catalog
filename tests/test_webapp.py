"""API + agent-loop tests. No network and no API key: the LLM is a scripted fake.

Run:  PYTHONPATH=src pytest -q
"""
import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from webapp.backend import main
from webapp.backend.agent import Agent

client = TestClient(main.app)

# The filter demo query, written as tool filters.
FANLESS_5G = [
    {"column": "cooling", "op": "eq", "value": "Fanless"},
    {"column": "op_temp_min_c", "op": "lte", "value": -20},
    {"column": "has_can", "op": "eq", "value": True},
    {"column": "cellular", "op": "eq", "value": "5G"},
    {"column": "lifecycle_status", "op": "eq", "value": "Active"},
]


def test_health():
    r = client.get("/api/health").json()
    assert r["status"] == "ok" and r["products"] == 20


def test_products_by_type():
    systems = client.get("/api/products", params={"type": "system"}).json()
    assert {p["id"] for p in systems} == {"AI_Blox_Blox_MX1010_1", "Aetina_AIB_MN33_S1", "Neousys_NRU_120S",
                                          "Seeed_Studio_reComputer_Industrial_J2012", "Vecow_EAC_2100"}
    assert len(client.get("/api/products", params={"type": "module"}).json()) == 12


def test_product_detail_has_page():
    p = client.get("/api/products/NVIDIA_Jetson_AGX_Orin_32GB").json()
    assert p["specs"]["memory_bw_gbps"] == {"value": 204.8, "unit": "GB/s", "page": 1, "origin": "spec table"}
    assert client.get("/api/products/nope").status_code == 404


def test_search_matches_demo_answer():
    r = client.post("/api/search", json={"filters": FANLESS_5G}).json()
    assert [m["id"] for m in r["matches"]] == ["Vecow_EAC_2100"]
    near = {m["id"]: m["failed_filter"]["column"] for m in r["near_misses"]}
    assert near == {"Seeed_Studio_reComputer_Industrial_J2012": "lifecycle_status",  # EOL
                    "Aetina_AIB_MN33_S1": "cooling"}                                # not stated


def test_not_stated_never_matches():
    r = client.post("/api/search", json={"filters": [{"column": "ip_rating", "op": "ne", "value": "IP67"}]}).json()
    assert [m["id"] for m in r["matches"]] == ["Seeed_Studio_reComputer_Industrial_J2012"]  # only IP40 is stated


def test_search_rejects_unknown_column():
    r = client.post("/api/search", json={"filters": [{"column": "price", "op": "lt", "value": 1}]})
    assert r.status_code == 422 and "unknown column" in r.json()["detail"]


def test_demo_has_five_recorded_answers():
    d = client.get("/api/demo").json()
    assert [x["type"] for x in d] == ["Look up", "Compare", "Filter", "Recommend", "Out of scope"]
    assert all(x["recorded_answer"] for x in d)


def test_chat_without_key_is_503(monkeypatch):
    monkeypatch.setattr(main, "agent", Agent(main.catalog, None))
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503


class FakeLLM:
    """First turn: call search_products. Second turn: answer in text."""
    def __init__(self):
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if len(self.calls) == 1:
            return NS(stop_reason="tool_use", content=[
                NS(type="tool_use", id="t1", name="search_products", input={"filters": FANLESS_5G})])
        return NS(stop_reason="end_turn", content=[NS(type="text", text="The Vecow EAC-2100 fits (p.1).")])


def test_chat_agent_loop(monkeypatch, tmp_path):
    fake = FakeLLM()
    monkeypatch.setattr(main, "agent", Agent(main.catalog, fake, model="test-model"))
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "fanless, -20C, CAN, 5G?"}]})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"].startswith("The Vecow EAC-2100")
    assert body["tool_calls"][0]["tool"] == "search_products"
    assert {"datasheet": "Vecow_EAC_2100_datasheet.pdf", "page": 1} in body["sources"]
    alts = {a["id"]: (a["requirement"], a["actual"]) for a in body["close_alternatives"]}
    assert alts == {"Seeed_Studio_reComputer_Industrial_J2012": ("lifecycle_status", "EOL"),
                    "Aetina_AIB_MN33_S1": ("cooling", "not stated")}
    # the tool result sent back to the model contains the exact match
    tool_msg = fake.calls[1]["messages"][-1]["content"][0]
    assert tool_msg["type"] == "tool_result" and "Vecow_EAC_2100" in tool_msg["content"]
    assert (tmp_path / "chat_log.jsonl").exists()


def test_feedback(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    r = client.post("/api/feedback", json={"question": "q", "answer": "a", "helpful": "yes"})
    assert r.json() == {"ok": True} and (tmp_path / "feedback.jsonl").read_text().count("\n") == 1


def test_ui_served():
    assert "Product Assistant" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200


class FakeOpenAI:
    """OpenAI-compatible fake (Groq/Gemini shape): one tool call, then a text answer."""
    def __init__(self):
        self.calls = []
        self.chat = NS(completions=self)

    def create(self, **kw):
        self.calls.append(kw)
        if len(self.calls) == 1:
            call = NS(id="c1", function=NS(name="get_products", arguments='{"ids": ["NVIDIA_Jetson_Orin_NX_16GB"]}'))
            return NS(choices=[NS(message=NS(content=None, tool_calls=[call]))])
        return NS(choices=[NS(message=NS(content="Orin NX 16GB: 157 TOPS in Super mode (p.1).", tool_calls=None))])


def test_chat_openai_compatible_loop(monkeypatch, tmp_path):
    fake = FakeOpenAI()
    monkeypatch.setattr(main, "agent", Agent(main.catalog, fake, model="llama-test", kind="openai", provider="groq"))
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Orin NX TOPS?"}]}).json()
    assert r["answer"].startswith("Orin NX 16GB") and r["tool_calls"][0]["tool"] == "get_products"
    assert {"datasheet": "NVIDIA_Jetson_Orin_NX_16GB_datasheet.pdf", "page": 1} in r["sources"]
    sent = fake.calls[1]["messages"]
    assert sent[0]["role"] == "system" and sent[-1]["role"] == "tool" and "157" in sent[-1]["content"]
    assert fake.calls[0]["tools"][0]["type"] == "function"


def test_provider_selection(monkeypatch):
    from webapp.backend import providers
    for k in ("ANTHROPIC_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    assert providers.make_agent_args()["client"] is None
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    a = providers.make_agent_args()
    assert (a["provider"], a["kind"], a["model"]) == ("groq", "openai", "openai/gpt-oss-120b")
    assert "llama-3.3-70b-versatile" in a["fallback_models"]
    assert "groq.com" in str(a["client"].base_url)
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    assert providers.make_agent_args()["model"] == "openai/gpt-oss-120b"


class ModelGone(Exception):
    status_code = 404


def test_model_fallback(monkeypatch, tmp_path):
    fake = FakeOpenAI()
    real = fake.create

    def create(**kw):
        if kw["model"] == "gone-model":
            raise ModelGone("The model `gone-model` does not exist or you do not have access to it.")
        return real(**kw)
    fake.create = create
    ag = Agent(main.catalog, fake, model="gone-model", kind="openai", provider="groq", fallback_models=["ok-model"])
    monkeypatch.setattr(main, "agent", ag)
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Orin NX TOPS?"}]})
    assert r.status_code == 200 and ag.model == "ok-model"
    assert all(c["model"] == "ok-model" for c in fake.calls)


def test_optional_tool_args_accept_null():
    from webapp.backend.agent import OPENAI_TOOLS
    cols = next(t for t in OPENAI_TOOLS if t["function"]["name"] == "list_columns")["function"]["parameters"]
    assert cols["properties"]["group"]["type"] == ["string", "null"]
    search = next(t for t in OPENAI_TOOLS if t["function"]["name"] == "search_products")["function"]["parameters"]
    assert search["properties"]["filters"]["type"] == "array"          # required: unchanged
    assert None in search["properties"]["type"]["enum"]


class ToolRejected(Exception):
    status_code = 400


def test_retry_once_on_rejected_tool_call(monkeypatch, tmp_path):
    fake = FakeOpenAI()
    real, state = fake.create, {"failed": False}

    def create(**kw):
        if not state["failed"]:
            state["failed"] = True
            raise ToolRejected("Error code: 400 - tool call validation failed: parameters for tool list_columns")
        return real(**kw)
    fake.create = create
    monkeypatch.setattr(main, "agent", Agent(main.catalog, fake, model="m", kind="openai", provider="groq"))
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    r = client.post("/api/chat", json={"messages": [{"role": "user", "content": "Orin NX TOPS?"}]})
    assert r.status_code == 200 and r.json()["answer"].startswith("Orin NX 16GB")


def _sse(text):
    out = []
    for block in text.strip().split("\n\n"):
        lines = dict(l.split(": ", 1) for l in block.splitlines() if not l.startswith(":"))
        if "event" in lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_chat_stream_reports_steps(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "agent", Agent(main.catalog, FakeLLM(), model="test-model"))
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    r = client.post("/api/chat/stream", json={"messages": [{"role": "user", "content": "fanless?"}]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = _sse(r.text)
    names = [e[0] for e in ev]
    assert names[-1] == "answer" and "step" in names
    labels = [d["label"] for n, d in ev if n == "step"]
    assert "Filtering all 20 products on 5 requirements" in labels
    assert ev[-1][1]["answer"].startswith("The Vecow EAC-2100") and ev[-1][1]["seconds"] >= 0


class RateLimited(Exception):
    status_code = 429
    response = NS(headers={"retry-after": "0"})


def test_rate_limit_wait_is_reported(monkeypatch, tmp_path):
    from webapp.backend import agent as agent_mod
    monkeypatch.setattr(agent_mod.time, "sleep", lambda s: None)
    fake = FakeOpenAI()
    real, state = fake.create, {"n": 0}

    def create(**kw):
        state["n"] += 1
        if state["n"] == 1:
            raise RateLimited("429 Too Many Requests")
        return real(**kw)
    fake.create = create
    monkeypatch.setattr(main, "agent", Agent(main.catalog, fake, model="m", kind="openai", provider="groq"))
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    ev = _sse(client.post("/api/chat/stream", json={"messages": [{"role": "user", "content": "x"}]}).text)
    waits = [d for n, d in ev if n == "step" and d["type"] == "waiting"]
    assert waits and waits[0]["seconds"] >= 1 and ev[-1][0] == "answer"


def test_model_sees_not_stated_for_inventable_facts():
    from webapp.backend.agent import _compact, run_tool
    nx, orin = _compact(run_tool(main.catalog, "get_products",
                                 {"ids": ["NVIDIA_Jetson_Orin_NX_16GB", "NVIDIA_Jetson_AGX_Orin_64GB"]}))
    assert nx["lifecycle_status"].startswith("NOT STATED") and nx["ai_tops_basis"].startswith("NOT STATED")
    assert orin["ai_tops_basis"] == "INT8 TOPS (sparse) (p.1)"     # stated in the summary -> kept as is


def test_not_stated_marker_respects_column_subsets():
    from webapp.backend.agent import _compact, run_tool
    (tx2,) = _compact(run_tool(main.catalog, "get_products", {"ids": ["NVIDIA_Jetson_TX2"], "columns": ["memory_gb"]}))
    assert tx2["lifecycle_status"] == "EOL (p.1)"                    # stated: never marked "not stated"
    r = _compact(run_tool(main.catalog, "search_products",
                          {"filters": [{"column": "gmsl_camera_inputs", "op": "gte", "value": 4}]}))
    assert r["matches"][0]["lifecycle_status"] == "Active (p.1)"


def test_bool_on_text_column_means_has_value():
    r = client.post("/api/search", json={"filters": [{"column": "cellular", "op": "eq", "value": True},
                                                     {"column": "gmsl_camera_inputs", "op": "gte", "value": 4}]}).json()
    assert [m["id"] for m in r["matches"]] == ["Vecow_EAC_2100"]


def test_close_alternatives_come_from_last_search_only():
    from webapp.backend.agent import _near_misses, run_tool
    acc = {}
    bad = run_tool(main.catalog, "search_products", {"filters": [{"column": "cellular", "op": "eq", "value": "LTE"}]})
    _near_misses("search_products", bad, acc)
    good = run_tool(main.catalog, "search_products", {"filters": FANLESS_5G})
    _near_misses("search_products", good, acc)
    assert set(acc) == {"Seeed_Studio_reComputer_Industrial_J2012", "Aetina_AIB_MN33_S1"}
