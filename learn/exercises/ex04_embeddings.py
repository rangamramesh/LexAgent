"""Lesson 04 exercise: embeddings and cosine similarity, by hand.

Run from the repo root:   python learn/exercises/ex04_embeddings.py
Optional, real model:     python learn/exercises/ex04_embeddings.py --real   (downloads ~70 MB once)
"""
import math
import sys

from lexagent.retrieval.embeddings import FastEmbedder, HashEmbedder


def cosine(a: list[float], b: list[float]) -> float:
    """1.0 = same direction (same meaning), 0 = unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


sentences = [
    "AI used to screen job applicants",
    "artificial intelligence for recruitment and hiring decisions",
    "screen job applicants",
    "the price of bananas in Berlin",
]
query = sentences[0]

real = "--real" in sys.argv
embedder = FastEmbedder("BAAI/bge-small-en-v1.5") if real else HashEmbedder(dim=512)
print(f"Embedder: {type(embedder).__name__}, each text becomes a list of {embedder.dim} numbers\n")

vecs = embedder.embed(sentences)
print("First 6 numbers of the first vector:", [round(x, 3) for x in vecs[0][:6]], "...\n")

print(f"Similarity to: {query!r}")
for s, v in zip(sentences, vecs):
    print(f"   {cosine(vecs[0], v):+.3f}  {s}")

if not real:
    print("""
Notice: the HashEmbedder only counts WORDS. "recruitment and hiring" scores near 0 because it shares
no words with the query, even though it means the same thing. A real embedding model fixes that.
Run with --real to see the difference (needs `pip install fastembed`, already in the project).""")

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Run with --real and compare the scores for sentence 2. What changed and why?
# b) Add the sentence "Art. 22" and query "automated decision-making". Which embedder does better?
#    (This is exactly why LexAgent ALSO uses keyword search: lesson 05.)
