"""Naive RAG baseline: one retrieval, one generation, no grading or verification.
Used by the evaluation harness to show what the agentic loop adds."""
from __future__ import annotations

from .agent import prompts as P
from .agent.graph import CITE_RE, _fmt_sources
from .llm import LLM
from .retrieval.hybrid import HybridRetriever


def naive_answer(question: str, llm: LLM, retriever: HybridRetriever, k: int = 6) -> dict:
    hits = retriever.search(question, k=k, rerank=False)
    sources = [{"citation": h.chunk.citation, "title": h.chunk.title, "text": h.chunk.text} for h in hits]
    answer = llm.chat(P.ANSWER, f"Question: {question}\n\nSources:\n{_fmt_sources(sources)}")
    used = {int(n) for n in CITE_RE.findall(answer) if 1 <= int(n) <= len(sources)}
    return {"answer": answer, "contexts": sources, "sources": [sources[n - 1] for n in sorted(used)]}
