"""Pick the LLM backend from whichever API key is set. First match wins.

| Env var            | Provider            | Cost                         | Default model            |
|--------------------|---------------------|------------------------------|--------------------------|
| ANTHROPIC_API_KEY  | Anthropic (Claude)  | paid                         | claude-sonnet-5-5        |
| GROQ_API_KEY       | Groq                | free tier, no credit card    | llama-3.3-70b-versatile  |
| GEMINI_API_KEY     | Google Gemini       | free tier                    | gemini-3.8-flash         |
| OPENAI_API_KEY     | OpenAI or any OpenAI-compatible URL (OPENAI_BASE_URL) | varies | set LLM_MODEL |

LLM_MODEL overrides the default model for any provider.
"""
from __future__ import annotations

import os

OPENAI_COMPATIBLE = {
    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.8-flash"),
    "openai": ("OPENAI_API_KEY", None, None),  # LLM_MODEL required
}


def make_agent_args() -> dict:
    """Return kwargs for Agent(...): client, model, kind, provider. client=None when no key is set."""
    override = os.getenv("LLM_MODEL") or None
    if os.getenv("ANTHROPIC_API_KEY", "").strip():
        import anthropic
        return {"client": anthropic.Anthropic(), "kind": "anthropic", "provider": "anthropic",
                "model": override or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")}
    for name, (env, base_url, model) in OPENAI_COMPATIBLE.items():
        key = os.getenv(env, "").strip()
        if key:
            if not (override or model):
                raise RuntimeError(f"{env} is set but LLM_MODEL is not: name the model to use")
            from openai import OpenAI
            base = os.getenv("OPENAI_BASE_URL") if name == "openai" else base_url
            return {"client": OpenAI(api_key=key, base_url=base), "kind": "openai", "provider": name,
                    "model": override or model}
    return {"client": None, "kind": "anthropic", "provider": None, "model": None}
