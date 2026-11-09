"""REST API. Run with `lexagent serve` and open http://127.0.0.1:8000/docs."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import __version__
from .agent import run

app = FastAPI(title="LexAgent", version=__version__,
              description="Self-correcting agentic RAG for EU AI Act, GDPR & DSA questions.")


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


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    try:
        res = run(req.question)
    except (RuntimeError, FileNotFoundError) as e:
        raise HTTPException(503, str(e))
    return AskResponse(answer=res["answer"], sources=res.get("sources", []),
                       verified=res.get("verified"), trace=res["trace"])
