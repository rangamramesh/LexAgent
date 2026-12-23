"""REST API and chat page. Run with `lexagent serve` and open http://127.0.0.1:8000.

GET  /              the chat page (same page as the hosted AWS demo).
GET  /health        status, plus which LLM provider and model are running.
POST /ask           returns the full answer as JSON.
POST /ask/stream    streams Server-Sent Events: one `step` event per agent node, then `result`.
                    This is what the hosted chat page uses to show the agent working live.
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__
from .agent import run, stream
from .config import get_settings
from .limits import DailyCap, RateLimiter

log = logging.getLogger("lexagent.api")

app = FastAPI(title="LexAgent", version=__version__,
              description="Self-correcting agentic RAG for EU AI Act, GDPR & DSA questions.")

_origins = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
if _origins:  # on AWS the function URL handles CORS, so this stays off there
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                       allow_headers=["content-type"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, examples=["Is a CV-screening tool high-risk under the AI Act?"])


class SourceOut(BaseModel):
    n: int
    citation: str
    title: str = ""
    url: str = ""
    text: str


class AskResponse(BaseModel):
    answer: str
    sources: list[SourceOut]
    verified: bool | None = None
    trace: list[dict]


@lru_cache
def _limits() -> tuple[RateLimiter, DailyCap]:
    s = get_settings()
    return RateLimiter(s.rate_limit_per_minute), DailyCap(s.daily_question_cap, s.usage_table)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def _check(req: AskRequest, request: Request) -> str:
    q = req.question.strip()
    if len(q) > get_settings().max_question_chars:
        raise HTTPException(413, f"Please keep questions under {get_settings().max_question_chars} characters.")
    rate, cap = _limits()
    if not rate.allow(_client_ip(request)):
        raise HTTPException(429, "Too many questions in a minute. Please wait a moment and try again.")
    if not cap.take():
        raise HTTPException(429, "The demo has reached today's question limit. Please try again tomorrow.")
    return q


WEB_PAGE = Path(__file__).parent / "web" / "index.html"


def _mode() -> str:
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        return "aws"
    if os.environ.get("K_SERVICE"):      # set by Google Cloud Run
        return "gcp"
    return "local"


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def chat_page():
    return WEB_PAGE.read_text(encoding="utf-8")


@app.get("/health")
def health():
    s = get_settings()
    return {"status": "ok", "version": __version__,
            "mode": _mode(),
            "provider": s.llm_provider, "model": s.llm_model}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, request: Request):
    q = _check(req, request)
    try:
        res = run(q)
    except (RuntimeError, FileNotFoundError) as e:
        raise HTTPException(503, str(e))
    return AskResponse(answer=res["answer"], sources=res.get("sources", []),
                       verified=res.get("verified"), trace=res["trace"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/ask/stream")
def ask_stream(req: AskRequest, request: Request):
    q = _check(req, request)

    def events():
        yield _sse("start", {"question": q})
        try:
            for kind, data in stream(q):
                yield _sse(kind, data)
        except Exception as e:  # the HTTP status is already sent; report the failure in-band
            log.exception("Agent failed on /ask/stream")   # full traceback in the server logs
            yield _sse("error", {"message": "The agent failed to answer. Please try again.",
                                 "detail": type(e).__name__})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
