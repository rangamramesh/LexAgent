"""Shared helpers so every exercise runs OFFLINE: no Ollama, no model download, no API key.

- `offline_settings()`  -> Settings that use the tiny "hash" embedder and no reranker
- `sample_chunks()`     -> chunks built from the small test fixtures in tests/fixtures/
- `sample_retriever()`  -> a HybridRetriever over those chunks, stored in memory
- `scripted_llm()`      -> a FakeLLM that answers like a real model would, but from a script

You do not need to understand this file on day one. Lesson 09 explains the FakeLLM idea.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from lexagent.config import Settings
from lexagent.ingest.chunker import chunk_regulation
from lexagent.llm import FakeLLM
from lexagent.retrieval.hybrid import HybridRetriever

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures"


def offline_settings() -> Settings:
    return Settings(embedding_backend="hash", use_reranker=False, llm_provider="fake", _env_file=None)


def sample_chunks():
    chunks = []
    for reg in ["ai_act", "gdpr"]:
        chunks += chunk_regulation((FIXTURES / f"{reg}_sample.txt").read_text(encoding="utf-8"), reg)
    return chunks


def sample_retriever(settings: Settings | None = None) -> HybridRetriever:
    return HybridRetriever.build(sample_chunks(), settings or offline_settings(), in_memory=True)


def numbered_passages(user_message: str) -> list[tuple[str, str]]:
    """Find '[1] GDPR, Art. 22 | title' lines in a prompt. Returns [(number, citation), ...]."""
    return re.findall(r"^\[(\d+)\] ([^|]+?) \|", user_message, flags=re.M)


def scripted_llm(*, out_of_scope: bool = False, grade_ok_after: int = 1, verifier_rejects_first: bool = False,
                 verbose: bool = True) -> FakeLLM:
    """A pretend LLM. It looks at the SYSTEM prompt to see which job it is doing (router, grader...)
    and replies with the kind of JSON a real model would return."""
    counts = {"grade": 0, "verify": 0}

    def handler(system: str, user: str, json_mode: bool) -> str:
        if "ROUTER" in system:
            reply = {"route": "out_of_scope", "regulations": [], "sub_questions": []} if out_of_scope else \
                    {"route": "regulatory", "regulations": ["ai_act", "gdpr"],
                     "sub_questions": ["Is AI for screening job applicants high-risk?",
                                       "GDPR rules on automated decisions about people"]}
        elif "GRADER" in system:
            counts["grade"] += 1
            relevant = [int(n) for n, cite in numbered_passages(user) if "Annex III" in cite or "Art. 22" in cite]
            reply = {"relevant": relevant, "sufficient": counts["grade"] >= grade_ok_after,
                     "missing": "" if counts["grade"] >= grade_ok_after else "the recruitment annex"}
        elif "REWRITER" in system:
            reply = {"queries": ["Annex III employment recruitment selection of candidates"], "regulations": []}
        elif "VERIFIER" in system:
            counts["verify"] += 1
            if verifier_rejects_first and counts["verify"] == 1:
                reply = {"supported": False, "unsupported_claims": ["Fines are always 100 million euro"]}
            else:
                reply = {"supported": True, "unsupported_claims": []}
        else:  # the ANSWER prompt: write a short answer that cites sources [1] and [2]
            n = len(numbered_passages(user))
            text = ("CV-screening AI is high-risk under the AI Act [1]. People have the right not to be "
                    "subject to decisions based solely on automated processing [2].") if n >= 2 else "See [1]."
            if verbose:
                print(f"      (fake LLM) ANSWER called with {n} sources")
            return text
        if verbose:
            role = next(r for r in ["ROUTER", "GRADER", "REWRITER", "VERIFIER"] if r in system)
            print(f"      (fake LLM) {role:<8} -> {json.dumps(reply)[:110]}")
        return json.dumps(reply)

    return FakeLLM(handler)
