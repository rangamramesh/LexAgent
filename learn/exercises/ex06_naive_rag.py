"""Lesson 06 exercise: the simplest possible RAG. Retrieve once, generate once.

Run from the repo root:   python learn/exercises/ex06_naive_rag.py
"""
from _offline import sample_retriever

from lexagent.agent import prompts as P
from lexagent.agent.graph import _fmt_sources
from lexagent.llm import FakeLLM
from lexagent.naive import naive_answer

seen_prompts = []


def handler(system, user, json_mode):
    seen_prompts.append(user)
    return "AI that screens job applicants is high-risk [1]."


ret = sample_retriever()
res = naive_answer("Is AI that screens job applicants high-risk?", FakeLLM(handler), ret, k=3)

print("STEP 1: retrieve -> these passages were pasted into the prompt:")
for i, c in enumerate(res["contexts"], 1):
    print(f"   [{i}] {c['citation']}")

print("\nSTEP 2: the exact USER message the LLM received (first 600 chars):")
print("   " + seen_prompts[0][:600].replace("\n", "\n   "))

print("\nThe SYSTEM prompt (rules for the model) was lexagent/agent/prompts.py ANSWER:")
print("   " + P.ANSWER.replace("\n", "\n   "))

print("\nSTEP 3: answer + the sources it actually cited:")
print("  ", res["answer"])
print("   cited:", [s["citation"] for s in res["sources"]])

print("""
What naive RAG CANNOT do: notice that the passages are wrong, search again, or check its own answer.
If retrieval misses, the answer is wrong. Lessons 07 and 08 fix that with an agent.""")

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Make the fake model cite [5] (a source that doesn't exist with k=3). What ends up in "sources"? Why?
# b) Use _fmt_sources to print two sources of your own making. Look at the "[n] citation | title" format.
_ = _fmt_sources
