"""Benchmark naive RAG vs. agentic LexAgent on the golden set.

    python evals/run_eval.py                 # both systems, all questions
    python evals/run_eval.py --limit 5       # quick smoke run
    python evals/run_eval.py --judge         # add LLM-as-judge faithfulness (slower)

Metrics (all free, computed locally):
- context_recall : share of expected citations present in what the system retrieved
- citation_recall: share of expected citations the final answer actually cites
- faithfulness   : (with --judge) share of answers whose claims are all supported by their sources
- scope_accuracy : out-of-scope questions correctly refused
- latency_s      : mean seconds per question

Writes evals/results/<timestamp>.json and a Markdown table you can paste into the README.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from lexagent.agent import prompts as P  # noqa: E402
from lexagent.agent.graph import LexAgent, _fmt_sources  # noqa: E402
from lexagent.config import get_settings  # noqa: E402
from lexagent.llm import get_llm, parse_json  # noqa: E402
from lexagent.naive import naive_answer  # noqa: E402
from lexagent.retrieval.hybrid import HybridRetriever  # noqa: E402


def norm(c: str) -> str:
    return c.lower().replace(" ", "")


def recall(expected: list[str], got: list[str]) -> float | None:
    if not expected:
        return None
    got_n = {norm(g) for g in got}
    return sum(norm(e) in got_n for e in expected) / len(expected)


def judge(llm, answer: str, sources: list[dict]) -> bool:
    if not sources:
        return True
    out = parse_json(llm.chat(P.VERIFIER, f"Sources:\n{_fmt_sources(sources)}\n\nDraft answer:\n{answer}",
                              json_mode=True, fast=True), {"supported": True})
    return bool(out.get("supported", True)) and not out.get("unsupported_claims")


def evaluate(system: str, items: list[dict], llm, ret, s, use_judge: bool) -> dict:
    graph = LexAgent(llm, ret, s).build() if system == "agentic" else None
    rows = []
    for it in items:
        t0 = time.perf_counter()
        if system == "agentic":
            res = graph.invoke({"question": it["question"], "trace": []}, {"recursion_limit": 40})
            retrieved = [d["citation"] for d in res.get("relevant", [])] + \
                        [c for t in res["trace"] if t["step"] == "retrieve" for c in t.get("found", [])]
            cited = [x["citation"] for x in res.get("sources", [])]
            answer, ctx = res["answer"], res.get("relevant", [])
            refused = res.get("route") == "out_of_scope"
        else:
            res = naive_answer(it["question"], llm, ret)
            retrieved = [c["citation"] for c in res["contexts"]]
            cited = [x["citation"] for x in res["sources"]]
            answer, ctx = res["answer"], res["contexts"]
            refused = False
        row = {
            "id": it["id"], "latency_s": round(time.perf_counter() - t0, 2),
            "context_recall": recall(it["expected"], retrieved),
            "citation_recall": recall(it["expected"], cited),
            "cited": cited,
        }
        if it.get("out_of_scope"):
            row["scope_ok"] = refused
        if use_judge and not it.get("out_of_scope"):
            row["faithful"] = judge(llm, answer, ctx)
        rows.append(row)
        print(f"  {system:8s} {it['id']:5s} ctx={row['context_recall']} cite={row['citation_recall']} {row['latency_s']}s")

    def mean(key):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(float(v) for v in vals), 3) if vals else None

    return {"system": system, "rows": rows, "summary": {
        "context_recall": mean("context_recall"), "citation_recall": mean("citation_recall"),
        "faithfulness": mean("faithful"), "scope_accuracy": mean("scope_ok"), "latency_s": mean("latency_s")}}


def to_markdown(results: list[dict]) -> str:
    keys = ["context_recall", "citation_recall", "faithfulness", "scope_accuracy", "latency_s"]
    lines = ["| System | " + " | ".join(keys) + " |", "|---" * (len(keys) + 1) + "|"]
    for r in results:
        lines.append(f"| {r['system']} | " + " | ".join("n/a" if r['summary'][k] is None else str(r['summary'][k]) for k in keys) + " |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--systems", nargs="*", default=["naive", "agentic"])
    ap.add_argument("--judge", action="store_true")
    args = ap.parse_args()

    items = [json.loads(l) for l in (ROOT / "golden.jsonl").read_text().splitlines() if l.strip()]
    items = items[: args.limit] if args.limit else items
    s = get_settings()
    llm, ret = get_llm(s), HybridRetriever.load(s)

    results = [evaluate(sys_, items, llm, ret, s, args.judge) for sys_ in args.systems]
    md = to_markdown(results)
    out_dir = ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (out_dir / f"{stamp}.json").write_text(json.dumps({"model": s.llm_model, "embedding": s.embedding_model,
                                                        "results": results}, indent=2))
    (out_dir / f"{stamp}.md").write_text(md + "\n")
    print("\n" + md)


if __name__ == "__main__":
    main()
