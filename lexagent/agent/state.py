from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class Source(TypedDict, total=False):
    n: int
    id: str
    citation: str
    title: str
    text: str
    url: str
    kind: str        # "article" | "recital" | "annex" | "web"


class AgentState(TypedDict, total=False):
    question: str
    route: str
    regulations: list[str]
    queries: list[str]
    docs: list[Source]            # candidates from the latest retrieval
    relevant: list[Source]        # accumulated evidence that passed grading
    sufficient: bool
    missing: str
    attempts: int
    web_used: bool
    answer: str
    gen_attempts: int
    feedback: str
    verified: bool
    unsupported: list[str]
    sources: list[Source]         # sources actually cited in the final answer
    trace: Annotated[list[dict[str, Any]], operator.add]
