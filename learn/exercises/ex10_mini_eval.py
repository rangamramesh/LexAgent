"""Lesson 10 exercise: run the evaluation harness on a tiny golden set, offline.

Run from the repo root:   python learn/exercises/ex10_mini_eval.py
"""
import sys

from _offline import REPO, offline_settings, sample_retriever, scripted_llm

sys.path.insert(0, str(REPO / "evals"))
import run_eval  # noqa: E402  (the real harness from evals/run_eval.py)

golden = [
    {"id": "g1", "question": "Is AI for screening job applicants high-risk?", "expected": ["AI Act, Annex III"]},
    {"id": "g2", "question": "Can a decision about me be fully automated?", "expected": ["GDPR, Art. 22"]},
    {"id": "g3", "question": "What does Art. 5 of the AI Act prohibit?", "expected": ["AI Act, Art. 5"]},
]

settings = offline_settings()
ret = sample_retriever(settings)
results = []
for system in ["naive", "agentic"]:
    print(f"\n== {system} ==")
    results.append(run_eval.evaluate(system, golden, scripted_llm(verbose=False), ret, settings, use_judge=True))

print("\nRESULTS TABLE (this is what goes into the README):\n")
print(run_eval.to_markdown(results))
print("""
How to read it:
  context_recall  = did retrieval FIND the expected articles?   (1.0 = all of them)
  citation_recall = did the final answer CITE them?
  faithfulness    = did the judge find every claim supported by the sources?
NOTE: the fake LLM always cites [1][2], so these numbers only show how the harness works.
Real numbers come from `python evals/run_eval.py` with Ollama running (lesson 10, part 4).""")

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Add a golden item about GDPR recital 71 and run again. Did context_recall change?
# b) Add {"id": "g4", "question": "pizza?", "expected": [], "out_of_scope": True}.
#    Which metric does it affect? (Hint: scope_accuracy, but only with an LLM that refuses pizza.)
