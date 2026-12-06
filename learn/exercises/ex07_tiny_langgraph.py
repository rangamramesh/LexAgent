"""Lesson 07 exercise: your first LangGraph graph, with a loop, in about 40 lines.

The "agent" writes a draft, a checker reviews it, and if the draft is too short it loops back.
This is the same shape as LexAgent's generate -> verify -> generate loop.

Run from the repo root:   python learn/exercises/ex07_tiny_langgraph.py
"""
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph


# 1) STATE: the shared notebook every node reads from and writes to.
class State(TypedDict, total=False):
    topic: str
    draft: str
    attempts: int
    approved: bool
    log: Annotated[list[str], operator.add]   # "add" = new items are APPENDED, not overwritten


# 2) NODES: plain functions. They receive the state and return ONLY the keys they want to change.
def write(state: State) -> dict:
    n = state.get("attempts", 0) + 1
    draft = f"{state['topic']}." + " More detail." * n        # pretend each retry is longer
    return {"draft": draft, "attempts": n, "log": [f"write #{n}: {len(draft)} chars"]}


def check(state: State) -> dict:
    ok = len(state["draft"]) >= 60
    return {"approved": ok, "log": [f"check: {'approved' if ok else 'too short'}"]}


# 3) EDGE FUNCTION: looks at the state and returns the NAME of the next node.
def after_check(state: State) -> str:
    if state["approved"] or state["attempts"] >= 5:   # always cap loops!
        return "done"
    return "write"


def done(state: State) -> dict:
    return {"log": ["done"]}


# 4) WIRE IT UP
g = StateGraph(State)
g.add_node("write", write)
g.add_node("check", check)
g.add_node("done", done)
g.add_edge(START, "write")
g.add_edge("write", "check")
g.add_conditional_edges("check", after_check, ["write", "done"])
g.add_edge("done", END)
app = g.compile()

# 5) RUN IT
result = app.invoke({"topic": "High-risk AI needs human oversight", "log": []})
print("Steps taken:")
for line in result["log"]:
    print("  ", line)
print("\nFinal draft:", result["draft"])
print("Attempts:", result["attempts"])

print("\nThe graph as a Mermaid diagram (paste into https://mermaid.live to see it):")
print(app.get_graph().draw_mermaid())

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Change the 60 to 200. What stops the loop now? Remove the attempts cap and see the error
#    LangGraph raises (GraphRecursionError). That is why LexAgent passes recursion_limit=40.
# b) Remove `Annotated[..., operator.add]` from `log` (make it a plain list[str]). What happens to the log?
# c) Add a node "shorten" that runs when the draft is over 150 chars.
