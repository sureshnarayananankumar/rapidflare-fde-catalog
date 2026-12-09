"""FastAPI app: catalog API + chat agent + the web UI.

Run:  uvicorn webapp.backend.main:app --reload      (from the repo root)
Env:  one LLM key enables /api/chat (without one the UI shows recorded demo answers):
        GROQ_API_KEY (free) | GEMINI_API_KEY (free tier) | ANTHROPIC_API_KEY | OPENAI_API_KEY
        see providers.py; LLM_MODEL overrides the default model
      CATALOG_DIR         default ./catalog (the pipeline's output)
      RATE_LIMIT_PER_10_MIN  chat requests per IP, default 30
      LOG_DIR             where questions, answers and feedback are appended (JSONL), default ./data
"""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import Agent
from .catalog import Catalog, FilterError
from .providers import make_agent_args

ROOT = Path(__file__).resolve().parents[2]
CATALOG_DIR = Path(os.getenv("CATALOG_DIR", ROOT / "catalog"))
FRONTEND = ROOT / "webapp" / "frontend"
DEMO_FILE = ROOT / "agent" / "demo_transcripts.json"
LOG_DIR = Path(os.getenv("LOG_DIR", ROOT / "data"))


def _append(name: str, record: dict) -> None:
    """Append one JSON line for later review. Logging must never break a request."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_DIR / name, "a") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **record}, ensure_ascii=False) + "\n")
    except OSError:
        log.warning("could not write %s", name)


catalog = Catalog.load(CATALOG_DIR)
agent = Agent(catalog, **make_agent_args())
app = FastAPI(title="NVIDIA Marketplace Product Assistant", version="1.0")
log = logging.getLogger("assistant")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

# ---------- simple per-IP rate limit for the paid endpoint
_hits: dict[str, deque] = defaultdict(deque)
LIMIT = int(os.getenv("RATE_LIMIT_PER_10_MIN", "30"))


def _rate_limit(ip: str) -> None:
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 600:
        q.popleft()
    if len(q) >= LIMIT:
        raise HTTPException(429, "Too many questions. Please wait a few minutes.")
    q.append(now)


# ---------- models
class Filter(BaseModel):
    column: str
    op: Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains", "is_set", "not_set"]
    value: Any = None


class SearchRequest(BaseModel):
    filters: list[Filter] = Field(default_factory=list)
    type: Literal["module", "kit", "system"] | None = None


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=20)


class Feedback(BaseModel):
    question: str = Field(max_length=4000)
    answer: str = Field(max_length=20000)
    helpful: Literal["yes", "no"]


# ---------- API
@app.get("/api/health")
def health():
    return {"status": "ok", "products": len(catalog.products), "llm_configured": agent.ready(),
            "provider": agent.provider if agent.ready() else None, "model": agent.model if agent.ready() else None}


@app.get("/api/products")
def products(type: Literal["module", "kit", "system"] | None = None, q: str | None = Query(None, max_length=100)):
    return catalog.list(type, q)


@app.get("/api/products/{pid}")
def product(pid: str):
    try:
        return catalog.detail(pid)
    except KeyError:
        raise HTTPException(404, f"No product '{pid}'")


@app.get("/api/columns")
def columns():
    return catalog.dictionary


@app.post("/api/search")
def search(req: SearchRequest):
    try:
        return catalog.search([f.model_dump() for f in req.filters], req.type)
    except FilterError as e:
        raise HTTPException(422, str(e))


@app.get("/api/demo")
def demo():
    """The five demo questions, with the answers recorded from the live agent."""
    return json.loads(DEMO_FILE.read_text()) if DEMO_FILE.exists() else []


@app.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    if req.messages[-1].role != "user":
        raise HTTPException(422, "The last message must be from the user")
    if not agent.ready():
        raise HTTPException(503, "The live assistant is not configured on this server (no AI API key).")
    _rate_limit(request.client.host if request.client else "unknown")
    try:
        result = agent.answer([m.model_dump() for m in req.messages])
        _append("chat_log.jsonl", {"question": req.messages[-1].content, "answer": result["answer"],
                                   "tools": result["tool_calls"]})
        return result
    except Exception as e:  # upstream API errors: don't leak details to the browser
        log.exception("chat failed: %s", type(e).__name__)
        if getattr(e, "status_code", None) == 429:
            raise HTTPException(429, "The free AI tier is busy. Please wait 30 seconds and ask again.")
        raise HTTPException(502, "The assistant could not answer right now. Please try again.")


@app.post("/api/chat/stream")
def chat_stream(req: ChatRequest, request: Request):
    """Same as /api/chat, but streams progress as Server-Sent Events so the UI can show what the agent is doing:
    event: step   {"type": "thinking"|"tool"|"waiting", "label": ..., "seconds"?: n}
    event: answer {"answer", "tool_calls", "sources", "seconds"}
    event: error  {"status", "detail"}
    """
    if req.messages[-1].role != "user":
        raise HTTPException(422, "The last message must be from the user")
    if not agent.ready():
        raise HTTPException(503, "The live assistant is not configured on this server (no AI API key).")
    _rate_limit(request.client.host if request.client else "unknown")
    history = [m.model_dump() for m in req.messages]
    events: queue.Queue = queue.Queue()
    started = time.time()

    def work():
        try:
            result = agent.answer(history, on_step=lambda st: events.put(("step", st)))
            result["seconds"] = round(time.time() - started, 1)
            _append("chat_log.jsonl", {"question": history[-1]["content"], "answer": result["answer"],
                                       "tools": result["tool_calls"], "seconds": result["seconds"]})
            events.put(("answer", result))
        except Exception as e:
            log.exception("chat failed: %s", type(e).__name__)
            busy = getattr(e, "status_code", None) == 429
            events.put(("error", {"status": 429 if busy else 502,
                                  "detail": "The free AI tier is busy. Please wait 30 seconds and ask again."
                                  if busy else "The assistant could not answer right now. Please try again."}))
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while True:
            try:
                item = events.get(timeout=15)
            except queue.Empty:
                yield ": keep-alive\n\n"  # stop proxies from closing an idle connection
                continue
            if item is None:
                return
            name, data = item
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/feedback")
def feedback(fb: Feedback):
    _append("feedback.jsonl", fb.model_dump())
    return {"ok": True}


# ---------- web UI
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND / "index.html")
