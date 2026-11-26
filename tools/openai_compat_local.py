# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-580340fe5b0e65305604
"""Serve the local GGUF model through a minimal OpenAI-compatible endpoint.

    python -m tools.openai_compat_local --port 8020 [--model models\\qwen2.5-1.5b-instruct-q4_k_m.gguf]

POST /v1/chat/completions accepts the OpenAI request format, including response_format
{"type": "json_schema"} (turned into a llama.cpp grammar), {"type": "json_object"} and none.
Used to test the OpenAI-compatible engine end to end with a real model and no API key; it
also lets other programs use the local model. Listens on 127.0.0.1 only.
"""
from __future__ import annotations

import argparse
import time
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


class ChatRequest(BaseModel):
    model: str = "local"
    messages: list[dict]
    temperature: float | None = None
    max_tokens: int | None = None
    max_completion_tokens: int | None = None
    response_format: dict | None = None


def build_app(engine) -> FastAPI:
    from brain.llm.commander import chatml
    app = FastAPI(title="local OpenAI-compatible endpoint", docs_url=None, redoc_url=None)

    @app.post("/v1/chat/completions")
    def chat(req: ChatRequest):
        system = "\n".join(m.get("content", "") for m in req.messages if m.get("role") == "system")
        user = "\n".join(m.get("content", "") for m in req.messages if m.get("role") == "user")
        rf = req.response_format or {}
        if rf.get("type") == "json_schema":
            schema = (rf.get("json_schema") or {}).get("schema")
            if not isinstance(schema, dict):
                raise HTTPException(400, "response_format.json_schema.schema is required")
            text = engine.generate(chatml(system, user), schema)
        elif rf.get("type") == "json_object":
            text = engine.generate(chatml(system, user), None)         # generic JSON grammar
        else:
            text = engine.generate(chatml(system, user), None, grammar=False)
        u = getattr(engine, "last_usage", {}) or {}
        return {"id": f"chatcmpl-{uuid.uuid4().hex[:12]}", "object": "chat.completion", "created": int(time.time()),
                "model": req.model, "choices": [{"index": 0, "finish_reason": "stop",
                                                 "message": {"role": "assistant", "content": text}}],
                "usage": {"prompt_tokens": u.get("prompt_tokens", 0), "completion_tokens": u.get("completion_tokens", 0),
                          "total_tokens": u.get("total_tokens", 0)}}

    @app.get("/v1/models")
    def models():
        return {"object": "list", "data": [{"id": getattr(engine, "model_name", "local"), "object": "model"}]}

    return app


def main() -> None:
    import uvicorn
    from brain.llm.engine import LlamaEngine
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8020)
    ap.add_argument("--model", default=None)
    a = ap.parse_args()
    uvicorn.run(build_app(LlamaEngine(a.model)), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
