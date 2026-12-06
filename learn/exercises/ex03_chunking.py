"""Lesson 03 exercise: turning a long legal text into citable chunks.

Run from the repo root:   python learn/exercises/ex03_chunking.py
"""
from _offline import FIXTURES

from lexagent.ingest.chunker import Chunk, chunk_regulation

text = (FIXTURES / "ai_act_sample.txt").read_text(encoding="utf-8")
print(f"The fixture is {len(text)} characters and {len(text.splitlines())} lines long.\n")

chunks = chunk_regulation(text, "ai_act")
print(f"chunk_regulation() produced {len(chunks)} chunks:\n")
print(f"  {'citation':<22} {'kind':<8} {'chapter':<34} chars")
for c in chunks:
    print(f"  {c.citation:<22} {c.kind:<8} {c.chapter[:33]:<34} {len(c.text)}")

art6 = next(c for c in chunks if c.citation == "AI Act, Art. 6")
print("\nOne chunk up close (a Python dataclass):")
print("  regulation:", art6.regulation)
print("  kind/ref  :", art6.kind, art6.ref)
print("  title     :", art6.title)
print("  id        :", art6.id, " <- stable: same article always gets the same id")
print("\nWhat actually gets embedded and indexed (citation + title + text):")
print("  " + art6.embed_text().replace("\n", "\n  "))

print("\nLong articles are split on paragraph boundaries but keep their reference:")
long_body = "\n".join(f"{i}. " + "lorem ipsum " * 40 for i in range(1, 8))
parts = chunk_regulation(f"HAVE ADOPTED THIS REGULATION:\nArticle 99\nA long article\n{long_body}", "gdpr")
for p in parts:
    print(f"  {p.citation}  part={p.part}  chars={len(p.text)}")

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Print every recital chunk from tests/fixtures/gdpr_sample.txt (kind == "recital").
# b) Create Chunk("gdpr", "article", "22", "title", "text A") and the same with "text B".
#    Compare their .id values. Why is that useful when you re-run ingestion?
# c) Change MAX_CHARS in lexagent/ingest/chunker.py to 500 (then change it back!).
#    How many parts does the long article above become?
