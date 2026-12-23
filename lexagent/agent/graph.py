"""The LexAgent graph.

    route ──► retrieve ──► grade ──┬─► generate ──► verify ──┬─► finalize
      │          ▲                 │       ▲                 │
      │          └──── rewrite ◄───┤       └── (feedback) ◄──┘
      │                            └─► web_search ──► generate      (optional)
      └─► out_of_scope / not_found ─► finalize
"""
from __future__ import annotations

import json
import re
import time
import threading
from typing import Any, Iterator

from langgraph.graph import END, START, StateGraph

from ..config import Settings, get_settings
from ..ingest.sources import SOURCES
from ..llm import LLM, get_llm, parse_json
from ..retrieval.hybrid import HybridRetriever
from . import prompts as P
from .state import AgentState, Source

CITE_RE = re.compile(r"\[(\d+)\]")


def _fmt_sources(sources: list[Source]) -> str:
    return "\n\n".join(f"[{i}] {s['citation']} | {s.get('title', '')}\n{s['text']}" for i, s in enumerate(sources, 1))


def _step(name: str, t0: float, **info: Any) -> dict[str, list[dict]]:
    return {"trace": [{"step": name, "ms": round((time.perf_counter() - t0) * 1000), **info}]}


class LexAgent:
    def __init__(self, llm: LLM, retriever: HybridRetriever, s: Settings | None = None):
        self.llm, self.ret, self.s = llm, retriever, s or get_settings()

    # ---------------- nodes ----------------
    def route(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        out = parse_json(self.llm.chat(P.ROUTER, st["question"], json_mode=True, fast=True),
                         {"route": "regulatory", "regulations": [], "sub_questions": []})
        regs = [r for r in out.get("regulations") or [] if r in SOURCES]
        subs = [q for q in out.get("sub_questions") or [] if isinstance(q, str) and q.strip()][:4]
        route = "out_of_scope" if out.get("route") == "out_of_scope" else "regulatory"
        return {"route": route, "regulations": regs, "queries": subs or [st["question"]],
                "attempts": 0, "gen_attempts": 0, "relevant": [], "web_used": False,
                **_step("route", t0, route=route, regulations=regs, sub_questions=subs)}

    def retrieve(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        seen = {d["id"] for d in st.get("relevant", [])}
        docs: list[Source] = []
        queries = list(dict.fromkeys(st["queries"] + ([st["question"]] if st.get("attempts", 0) == 0 else [])))
        for q in queries:
            for h in self.ret.search(q, st.get("regulations") or None, k=self.s.top_k_final):
                if h.chunk.id in seen:
                    continue
                seen.add(h.chunk.id)
                src = SOURCES.get(h.chunk.regulation)
                docs.append(Source(id=h.chunk.id, citation=h.chunk.citation, title=h.chunk.title,
                                   text=h.chunk.text, kind=h.chunk.kind, url=src.url if src else ""))
        docs = docs[: self.s.top_k_final * 2]
        return {"docs": docs, "attempts": st.get("attempts", 0) + 1,
                **_step("retrieve", t0, queries=queries, found=[d["citation"] for d in docs])}

    def grade(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        docs = st.get("docs", [])
        if not docs:
            return {"sufficient": False, "missing": "no passages retrieved", **_step("grade", t0, relevant=[])}
        out = parse_json(self.llm.chat(P.GRADER, f"Question: {st['question']}\n\nPassages:\n{_fmt_sources(docs)}",
                                       json_mode=True, fast=True), {"relevant": [], "sufficient": False})
        idx = {int(n) for n in out.get("relevant", []) if str(n).isdigit() and 1 <= int(n) <= len(docs)}
        relevant = st.get("relevant", []) + [d for i, d in enumerate(docs, 1) if i in idx]
        sufficient = bool(out.get("sufficient")) and bool(relevant)
        return {"relevant": relevant, "sufficient": sufficient, "missing": out.get("missing", ""),
                **_step("grade", t0, relevant=[docs[i - 1]["citation"] for i in sorted(idx)], sufficient=sufficient)}

    def rewrite(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        msg = (f"Question: {st['question']}\nAlready tried: {st['queries']}\n"
               f"Missing: {st.get('missing') or 'unclear'}")
        out = parse_json(self.llm.chat(P.REWRITER, msg, json_mode=True, fast=True), {})
        queries = [q for q in out.get("queries") or [] if isinstance(q, str) and q.strip()][:3] or [st["question"]]
        regs = [r for r in out.get("regulations") or [] if r in SOURCES]
        return {"queries": queries, "regulations": regs,  # empty list widens search to all regulations
                **_step("rewrite", t0, queries=queries)}

    def web_search(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        from .tools import web_search
        hits = web_search(st["question"] + " EU regulation")
        docs = [Source(id=f"web{i}", citation=h["title"][:80], title="web result", text=h["body"],
                       url=h["href"], kind="web") for i, h in enumerate(hits)]
        return {"relevant": st.get("relevant", []) + docs, "web_used": True,
                **_step("web_search", t0, found=[d["url"] for d in docs])}

    def generate(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        sources = st["relevant"]
        user = f"Question: {st['question']}\n\nSources:\n{_fmt_sources(sources)}"
        if st.get("feedback"):
            user += f"\n\nA reviewer flagged these claims as unsupported. Remove or fix them:\n{st['feedback']}"
        answer = self.llm.chat(P.ANSWER, user)
        return {"answer": answer, "gen_attempts": st.get("gen_attempts", 0) + 1,
                **_step("generate", t0, n_sources=len(sources))}

    def verify(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        user = f"Sources:\n{_fmt_sources(st['relevant'])}\n\nDraft answer:\n{st['answer']}"
        out = parse_json(self.llm.chat(P.VERIFIER, user, json_mode=True, fast=True), {"supported": True})
        bad = [c for c in out.get("unsupported_claims") or [] if isinstance(c, str)]
        ok = bool(out.get("supported", True)) and not bad
        return {"verified": ok, "unsupported": bad, "feedback": json.dumps(bad) if bad else "",
                **_step("verify", t0, supported=ok, unsupported=bad)}

    def finalize(self, st: AgentState) -> dict:
        t0 = time.perf_counter()
        if st.get("route") == "out_of_scope":
            return {"answer": P.OUT_OF_SCOPE, "sources": [], **_step("finalize", t0)}
        if not st.get("answer"):
            return {"answer": P.NOT_FOUND, "sources": [], **_step("finalize", t0)}
        rel = st["relevant"]
        used = sorted({int(n) for n in CITE_RE.findall(st["answer"]) if 1 <= int(n) <= len(rel)})
        sources = [Source(n=n, **rel[n - 1]) for n in used]
        answer = st["answer"]
        if st.get("unsupported"):
            answer += "\n\n> ⚠️ The verifier could not confirm: " + "; ".join(st["unsupported"])
        answer += f"\n\n{P.DISCLAIMER}"
        return {"answer": answer, "sources": sources, **_step("finalize", t0, cited=len(sources))}

    # ---------------- edges ----------------
    def after_route(self, st: AgentState) -> str:
        return "retrieve" if st["route"] == "regulatory" else "finalize"

    def after_grade(self, st: AgentState) -> str:
        if st.get("sufficient"):
            return "generate"
        if st["attempts"] < self.s.max_retrieval_attempts:
            return "rewrite"
        if self.s.web_search_enabled and not st.get("web_used"):
            return "web_search"
        return "generate" if st.get("relevant") else "finalize"  # partial evidence, or give up honestly

    def after_verify(self, st: AgentState) -> str:
        if st.get("verified") or st["gen_attempts"] >= self.s.max_generation_attempts:
            return "finalize"
        return "generate"

    def build(self):
        g = StateGraph(AgentState)
        for name in ["route", "retrieve", "grade", "rewrite", "web_search", "generate", "verify", "finalize"]:
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "route")
        g.add_conditional_edges("route", self.after_route, ["retrieve", "finalize"])
        g.add_edge("retrieve", "grade")
        g.add_conditional_edges("grade", self.after_grade, ["generate", "rewrite", "web_search", "finalize"])
        g.add_edge("rewrite", "retrieve")
        g.add_edge("web_search", "generate")
        g.add_edge("generate", "verify")
        g.add_conditional_edges("verify", self.after_verify, ["generate", "finalize"])
        g.add_edge("finalize", END)
        return g.compile()


_cached: dict[str, Any] = {}


def build_graph(llm: LLM | None = None, retriever: HybridRetriever | None = None, s: Settings | None = None):
    s = s or get_settings()
    return LexAgent(llm or get_llm(s), retriever or HybridRetriever.load(s), s).build()


_build_lock = threading.Lock()


def _graph(graph=None):
    """The shared agent graph, built once. The lock matters on a server: two first requests
    arriving together must not both open the embedded Qdrant index (it allows one client)."""
    if graph is not None:
        return graph
    with _build_lock:
        if "graph" not in _cached:
            _cached["graph"] = build_graph()
        return _cached["graph"]


def run(question: str, graph=None) -> AgentState:
    return _graph(graph).invoke({"question": question, "trace": []}, {"recursion_limit": 40})


def stream(question: str, graph=None) -> Iterator[tuple[str, dict]]:
    """Run the agent and yield ("step", trace_entry) as each node finishes, then ("result", final).

    Lets a UI show the agent working (route → retrieve → grade → ...) instead of a spinner.
    """
    state: dict[str, Any] = {"question": question, "trace": []}
    for chunk in _graph(graph).stream({"question": question, "trace": []}, {"recursion_limit": 40},
                                      stream_mode="updates"):
        for update in chunk.values():
            if not update:
                continue
            for entry in update.get("trace", []):
                state["trace"].append(entry)
                yield "step", entry
            state.update({k: v for k, v in update.items() if k != "trace"})
    yield "result", {"answer": state.get("answer", ""), "sources": state.get("sources", []),
                     "verified": state.get("verified"), "trace": state["trace"]}
