# Lesson 05: Hybrid retrieval (vectors + keywords + lookup + rerank)

🎯 **Goal:** Understand how LexAgent combines several search methods into one ranked list, and be able to explain Reciprocal Rank Fusion with numbers.

⏱️ **Time:** 3 hours · **Exercise:** `python learn/exercises/ex05_hybrid_search.py`

---

## Step 1: Why combine methods?

🧠 Different questions need different search styles:

| Question | Best method |
|---|---|
| "Can AI be used to pick job candidates?" | **Meaning** (vector). The law says "recruitment or selection of natural persons". |
| "What does Annex III cover?" | **Exact words** (keyword). "Annex III" must match. |
| "What does Art. 22 GDPR say?" | **Direct lookup**. Just fetch Article 22! |

**Hybrid retrieval** runs several methods and merges their results. LexAgent's pipeline in `HybridRetriever.search()`:

```mermaid
flowchart LR
    Q[question] --> V[Vector search<br/>top 20]
    Q --> B[BM25 keyword search<br/>top 20]
    Q --> L[Article lookup<br/>regex 'Art. N']
    V --> F[Reciprocal Rank Fusion]
    B --> F
    L -->|+1.0 bonus| F
    F --> R[Cross-encoder rerank<br/>optional]
    R --> K[top k = 6]
```

## Step 2: BM25 keyword search

🧠 **BM25** is the classic search-engine formula (pre-AI, still excellent). It scores a chunk higher when:
- it contains the query's words,
- those words are **rare** across all chunks (matching "annex" counts more than matching "shall"), and
- the chunk isn't extremely long (so long chunks don't win just by containing everything).

LexAgent uses the `rank_bm25` library. First the text is **tokenised**: lowercased, split into words, and common **stop words** removed ("the", "of", "what"…).

🔎 **In the code:** `hybrid.py`

```python
def tokenize(text):
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP]

self.bm25 = BM25Okapi([tokenize(c.embed_text()) for c in chunks])   # built once in __init__

def _bm25(self, query, regs, k):
    scores = self.bm25.get_scores(tokenize(query))                     # one score per chunk
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    ...  # keep the top k with score > 0, respecting the regulation filter
```

> Note: BM25 here runs **in memory** over all chunks. That's fine for a few thousand chunks. At millions you'd use a search engine (Elasticsearch/OpenSearch) or Qdrant's sparse vectors.

## Step 3: Exact article lookup

🔎 `lookup()` uses the regex `ARTICLE_MENTION_RE` to find "Art. 22" / "article 22" in the **question**, then returns those exact article chunks. It's simple and powerful: if a user names an article, they want that article.

## Step 4: Reciprocal Rank Fusion (RRF), the key idea

🧠 Problem: vector scores (like 0.83) and BM25 scores (like 12.7) are on **different scales**. You can't just add them.

RRF ignores the scores and uses only **ranks** (positions in each list):

```
RRF score(chunk) = Σ over each list   1 / (60 + rank)        (rank starts at 0)
```

**Worked example.** Query: "What does Art. 22 say about automated decisions?"

| Chunk | Vector rank | BM25 rank | Calculation | Lookup | Total |
|---|---|---|---|---|---|
| GDPR Art. 22 | 0 | 0 | 1/60 + 1/60 = 0.0333 | +1.0 | **1.0333** |
| GDPR Art. 6 | 1 | 4 | 1/61 + 1/64 = 0.0164 + 0.0156 | | **0.0320** |
| GDPR Recital 71 | (not in top 5 here) | 1 | 1/61 = 0.0164 | | lower |

Insights:
- A chunk found by **both** methods beats a chunk found by only one. Agreement is a strong signal.
- The **60** dampens the gap between rank 0 and rank 1, so one list can't dominate. It's the value from the original RRF paper.
- The lookup bonus (+1.0) is huge on purpose: **explicitly named articles always come first**.

🔎 **In the code:** this is the heart of `search()`:

```python
for name, ids in ranked.items():                      # "vector" list, then "bm25" list
    for rank, cid in enumerate(ids):
        fused[cid] = fused.get(cid, 0.0) + 1.0 / (60 + rank)
        found.setdefault(cid, set()).add(name)         # remember WHO found it (nice for debugging)
for cid in self.lookup(query, regs):
    fused[cid] = fused.get(cid, 0.0) + 1.0
```

## Step 5: Reranking with a cross-encoder

🧠 Embeddings compare question and chunk **separately** (each becomes a vector, then we compare vectors). A **cross-encoder** reads the question and the chunk **together** and outputs a relevance score. It's much more accurate, but slower, so we only run it on the top ~15–18 candidates after fusion. Think of it as **cheap wide net first, expensive careful judge second**.

LexAgent uses `Xenova/ms-marco-MiniLM-L-6-v2` via fastembed (local, free). It's **optional**. If it fails to load, retrieval still works (see `_load_reranker`: "an optimisation, never a hard dependency"). Tests and exercises turn it off.

## Step 6: Metadata filtering

`search(query, regulations=["gdpr"])` passes the regulation list to both Qdrant (as a payload filter) and BM25 (by checking `chunk.regulation`). The **router** in the agent decides which regulations to search (lesson 08).

## ▶️ Run it

```bash
python learn/exercises/ex05_hybrid_search.py
python learn/exercises/ex05_hybrid_search.py "recruitment of job candidates"
python learn/exercises/ex05_hybrid_search.py "human oversight of high-risk systems"
```

For each query, compare the vector list and the BM25 list, then see how fusion combines them, and which methods found each result (`found by: bm25, lookup, vector`).

## ✍️ Your turn

1. Do the tasks in the exercise file, especially computing an RRF score by hand.
2. Read `tests/test_retrieval.py`. Each test checks one behaviour from this lesson. Which one?
3. Explain to an imaginary interviewer, in 60 seconds, why LexAgent uses hybrid search. Record yourself if you can.

## 💬 Interview corner

<details><summary>Explain your retrieval pipeline.</summary>

Hybrid: dense vector search in Qdrant for meaning, BM25 for exact legal terms like "Annex III", and a regex lookup when the user names an article. I merge the lists with Reciprocal Rank Fusion, which uses ranks so the incompatible score scales don't matter, add a strong bonus for explicitly named articles, then optionally rerank the top candidates with a local cross-encoder. Everything supports a metadata filter by regulation.
</details>

<details><summary>Why RRF instead of a weighted sum of scores?</summary>

BM25 and cosine scores live on different, query-dependent scales, so weights are brittle and need tuning. RRF needs no normalisation or training, rewards documents that several retrievers agree on, and is robust in practice. The constant k=60 stops any single list from dominating.
</details>

<details><summary>What's the difference between a bi-encoder and a cross-encoder?</summary>

A bi-encoder (embedding model) encodes query and document separately, so documents can be pre-computed and searched fast: good for recall over millions. A cross-encoder encodes the pair together, which is more accurate but must run per pair at query time, so it's used only to rerank a short candidate list.
</details>

<details><summary>How would you scale this to millions of documents?</summary>

Run Qdrant as a service (or cluster) with HNSW tuning, replace the in-memory BM25 with sparse vectors in Qdrant or an OpenSearch index, cache query embeddings, batch the reranker or use a GPU, and pre-filter by metadata early.
</details>

## ✅ Checklist

- [ ] I can explain when vectors win, when keywords win, and when lookup wins.
- [ ] I can compute an RRF score by hand and explain the 60.
- [ ] I can explain bi-encoder vs cross-encoder.
- [ ] I know which test checks which retrieval behaviour.

➡️ Next: [Lesson 06: Naive RAG](06-naive-rag.md)
