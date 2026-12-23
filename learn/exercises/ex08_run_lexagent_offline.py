"""Lesson 08 exercise: run the REAL LexAgent graph offline and watch every decision it makes.

The graph, retriever and prompts are the real ones. Only the LLM is scripted (see _offline.py),
so you can force each path through the graph.

Run from the repo root:
  python learn/exercises/ex08_run_lexagent_offline.py              # happy path
  python learn/exercises/ex08_run_lexagent_offline.py rewrite      # evidence weak first -> rewrite loop
  python learn/exercises/ex08_run_lexagent_offline.py verify        # verifier rejects first draft
  python learn/exercises/ex08_run_lexagent_offline.py pizza        # out-of-scope question
"""
import sys

from _offline import offline_settings, sample_retriever, scripted_llm

from lexagent.agent.graph import LexAgent

mode = sys.argv[1] if len(sys.argv) > 1 else "happy"
llm = scripted_llm(out_of_scope=(mode == "pizza"),
                   grade_ok_after=2 if mode == "rewrite" else 1,
                   verifier_rejects_first=(mode == "verify"))
settings = offline_settings()
graph = LexAgent(llm, sample_retriever(settings), settings).build()

question = "Best pizza in Berlin?" if mode == "pizza" else \
    "We screen CVs with AI. What do the AI Act and GDPR require?"
print(f"MODE: {mode}\nQUESTION: {question}\n\nLive LLM calls:")

result = graph.invoke({"question": question, "trace": []}, {"recursion_limit": 40})

print("\nTRACE (the path the agent took, from result['trace']):")
for t in result["trace"]:
    extras = {k: v for k, v in t.items() if k not in ("step", "ms")}
    print(f"  -> {t['step']:<10} {str(extras)[:95]}")

print("\nFINAL ANSWER:\n  " + result["answer"].replace("\n", "\n  "))
print("\nSOURCES:", [f"[{s['n']}] {s['citation']}" for s in result.get("sources", [])])
print(f"\nLLM calls made: {len(llm.calls)}")

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Run all four modes. Draw (on paper) the path each one took through the graph in lesson 08.
# b) In "rewrite" mode, which node changed state["queries"]? Find it in lexagent/agent/graph.py.
# c) Set max_retrieval_attempts=1 in offline_settings() (Settings(..., max_retrieval_attempts=1))
#    and run "rewrite" again. What path does it take now, and why?
