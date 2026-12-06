"""Lesson 05 exercise: see vector search, BM25 and Reciprocal Rank Fusion side by side.

Run from the repo root:   python learn/exercises/ex05_hybrid_search.py "your question here"
"""
import sys

from _offline import sample_retriever

ret = sample_retriever()
query = sys.argv[1] if len(sys.argv) > 1 else "What does Art. 22 say about automated decisions?"
print(f"Query: {query!r}   (index holds {len(ret.chunks)} chunks)\n")

cite = {c.id: c.citation for c in ret.chunks}
vector_ids = ret._vector(query, None, 5)
bm25_ids = ret._bm25(query, None, 5)
lookup_ids = ret.lookup(query, None)

print("1) Vector search (meaning)       2) BM25 (exact words)")
for i in range(5):
    v = cite[vector_ids[i]] if i < len(vector_ids) else ""
    b = cite[bm25_ids[i]] if i < len(bm25_ids) else ""
    print(f"   rank {i}: {v:<24}   rank {i}: {b}")
print("\n3) Exact article lookup (regex finds 'Art. N' in the question):", [cite[i] for i in lookup_ids] or "none")

print("\n4) Reciprocal Rank Fusion: score = 1/(60 + rank) from each list, +1.0 for a lookup hit")
for h in ret.search(query, k=5, rerank=False):
    print(f"   {h.score:.4f}  {h.chunk.citation:<22} found by: {', '.join(h.sources)}")

print("\n5) Same search, filtered to GDPR only (metadata filter):")
for h in ret.search(query, ["gdpr"], k=3, rerank=False):
    print(f"   {h.chunk.citation}")

# --- YOUR TURN -----------------------------------------------------------------------------------
# a) Try:  python learn/exercises/ex05_hybrid_search.py "recruitment of job candidates"
#    Which list (vector or BM25) puts Annex III higher?
# b) Work out by hand the RRF score of a chunk ranked 0 by vector and 2 by BM25. Check it here.
# c) Why is 60 added to the rank? Try changing 60 to 1 in lexagent/retrieval/hybrid.py and compare.
