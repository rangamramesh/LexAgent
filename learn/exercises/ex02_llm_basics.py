"""Lesson 02 exercise: talking to an LLM through one small interface.

Run from the repo root:   python learn/exercises/ex02_llm_basics.py
Optional, real model:     python learn/exercises/ex02_llm_basics.py --real   (needs Ollama running)
"""
import sys

from lexagent.llm import FakeLLM, get_llm, parse_json

# --- Part 1: a fake LLM is just a function that returns text --------------------------------------
def my_handler(system: str, user: str, json_mode: bool) -> str:
    if json_mode:
        return '```json\n{"route": "regulatory", "regulations": ["gdpr"]}\n```'   # models often add ``` fences
    return f"You asked: {user!r}. (I am a fake model.)"


llm = FakeLLM(my_handler)
print("1) Plain text reply:")
print("  ", llm.chat("You are a helpful assistant.", "What is GDPR?"))

print("\n2) JSON reply (raw text from the 'model'):")
raw = llm.chat("Return JSON.", "Route this question", json_mode=True)
print("  ", repr(raw))
print("   parse_json() turns it into a Python dict:", parse_json(raw))

print("\n3) parse_json() is forgiving. It survives the chatter models add:")
for messy in ['Sure! Here you go: {"sufficient": true} Hope that helps!', "I am not JSON at all"]:
    print(f"   {messy!r:<60} -> {parse_json(messy, default={'sufficient': False})}")

print("\n4) FakeLLM remembers every call. Tests use this to check what the agent sent:")
for system, user in llm.calls:
    print(f"   system={system[:30]!r:<34} user={user[:30]!r}")

# --- Part 2 (optional): the same .chat() call against a real local model ---------------------------
if "--real" in sys.argv:
    print("\n5) Real model via Ollama (settings come from your .env file):")
    real = get_llm()
    print("  ", real.chat("Answer in one sentence.", "What does the GDPR protect?"))

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Change my_handler so that when the user message contains "pizza" it returns
#    '{"route": "out_of_scope"}' in JSON mode. Call llm.chat(..., json_mode=True) and print the dict.
# b) Why does LexAgent use a `default` in parse_json(...)? What would happen without one?
