# Lesson 04: Embeddings and vector search

🎯 **Goal:** Understand how a computer finds text with similar *meaning*, and how LexAgent stores chunks in a vector database (Qdrant).

⏱️ **Time:** 2–3 hours · **Exercise:** `python learn/exercises/ex04_embeddings.py`

---

## Step 1: Meaning as a list of numbers

🧠 An **embedding** turns text into a list of numbers, called a **vector**:

```
"AI used to screen job applicants"  ──► [0.12, -0.03, 0.88, ..., 0.41]   (384 numbers)
```

An **embedding model** is trained so that texts with **similar meaning get similar vectors**, even with different words:

```
"screen job applicants"           ┐  close together
"recruitment and hiring decisions"┘
"the price of bananas"            ── far away
```

**Analogy:** imagine every sentence as a point on a giant map. Sentences about hiring cluster in one neighbourhood, sentences about food in another. Searching means: "put my question on the map and find its nearest neighbours."

## Step 2: Measuring "close": cosine similarity

🧠 Two vectors are compared by the **angle** between them. **Cosine similarity** is:

```
cosine(a, b) = (a · b) / (|a| × |b|)

  a · b = a1*b1 + a2*b2 + ...       (dot product)
  |a|   = sqrt(a1² + a2² + ...)     (length)
```

- `1.0` = same direction = very similar meaning
- `0.0` = unrelated
- negative = opposite (rare with text)

**Tiny example by hand** (2 numbers instead of 384):

```
a = [1, 1],  b = [1, 0]
a · b = 1*1 + 1*0 = 1
|a| = sqrt(2) ≈ 1.414,   |b| = 1
cosine = 1 / 1.414 ≈ 0.707
```

✍️ Compute `cosine([1, 0], [0, 1])` by hand. (Answer: 0. They're at right angles.)

## Step 3: The two embedders in LexAgent

🔎 Open `lexagent/retrieval/embeddings.py`. Both classes follow the `Embedder` Protocol: `dim`, `embed(texts)`, `embed_query(text)`.

| Class | What it is | When |
|---|---|---|
| `FastEmbedder` | Real model `BAAI/bge-small-en-v1.5` (384 dimensions), running **locally on your CPU** via the `fastembed` library | Normal use. Free, no API key. |
| `HashEmbedder` | A toy: counts words using hashing. No meaning at all. | Tests and these exercises. Instant, no download. |

`HashEmbedder` is worth reading because it's simple: for each word, hash it to one of 512 slots and add ±1, then normalise the vector to length 1. Texts sharing words get similar vectors. **Synonyms don't**, and that's the difference from a real model.

Notice `embed` vs `embed_query`. Some models (like BGE) embed questions slightly differently from documents to improve matching, so the interface keeps them separate.

## ▶️ Run it

```bash
python learn/exercises/ex04_embeddings.py          # toy embedder, instant
python learn/exercises/ex04_embeddings.py --real   # real model, downloads ~70 MB once
```

With the toy embedder, "recruitment and hiring decisions" scores about **0.0** against "AI used to screen job applicants", because they share no words. With `--real`, it scores much higher, because the model understands they mean similar things. **That gap is the whole point of embeddings.**

## Step 4: Vector databases (Qdrant)

🧠 Comparing a question with every chunk one by one is fine for 15 chunks but slow for 15 million. A **vector database** stores vectors and finds nearest neighbours fast, using clever indexes (e.g. **HNSW**, a graph you can hop through to reach close points quickly). Examples: Qdrant, Pinecone, Weaviate, pgvector, Chroma, FAISS.

LexAgent uses **Qdrant in embedded mode**: it runs *inside* your Python process and saves to the folder `data/qdrant/`. There's no server to install, which makes it great for learning. In production you'd run Qdrant as a separate service and change one line.

Each stored item is a **point**:

```
point = { id: chunk.id (UUID),
          vector: [384 numbers],
          payload: {"regulation": "gdpr", "kind": "article", "ref": "22"} }   ← metadata
```

The **payload** allows **filtering**: "search only GDPR chunks".

🔎 **In the code:** `lexagent/retrieval/hybrid.py` → `HybridRetriever.build()`:

```python
client = QdrantClient(":memory:") if in_memory else QdrantClient(path=str(s.qdrant_path))  # (1)
client.create_collection(s.collection,
    vectors_config=models.VectorParams(size=emb.dim, distance=models.Distance.COSINE))     # (2)
vectors = emb.embed([c.embed_text() for c in chunks])                                     # (3)
client.upload_points(s.collection, points=[
    models.PointStruct(id=c.id, vector=v, payload={"regulation": c.regulation, ...})       # (4)
    for c, v in zip(chunks, vectors)])
```

1. Open Qdrant: in memory (tests) or on disk (real use).
2. Create a **collection** (like a table) that says vectors have `dim` numbers and are compared by cosine.
3. Embed every chunk's `embed_text()`.
4. Upload one point per chunk, with metadata.

And searching, in `_vector()`:

```python
flt = models.Filter(must=[models.FieldCondition(key="regulation", match=models.MatchAny(any=regs))])
res = self.client.query_points(self.s.collection, query=self.embedder.embed_query(query),
                               query_filter=flt, limit=k)
```

This embeds the question, then asks Qdrant for the `k` nearest chunks, optionally only from certain regulations.

## Step 5: Where vector search fails

🧠 Embeddings are great at meaning but **weak at exact tokens**: article numbers ("Art. 22"), codes ("Annex III"), names and rare terms. To a model, "Art. 22" and "Art. 23" look almost identical. Legal questions are full of such tokens. The fix is the next lesson: **hybrid search**.

## ✍️ Your turn

1. Do the tasks at the bottom of the exercise file.
2. In the exercise, add the sentence `"Art. 22"` and query `"Art. 23"` with `--real`. How similar are they? Is that good for legal search?
3. Look at `Settings` in `config.py`: which setting chooses the embedder? What value do the tests use (see `tests/conftest.py`)?

## 💬 Interview corner

<details><summary>What is an embedding?</summary>

A fixed-length vector of numbers that represents a text's meaning, produced by a model trained so that semantically similar texts have nearby vectors. We compare them with cosine similarity to find relevant passages for a question.
</details>

<details><summary>Why Qdrant, and why embedded mode?</summary>

Qdrant is a fast open-source vector DB with payload filtering, which I use to restrict search to one regulation. Embedded mode keeps the project zero-install and free. For production I'd run Qdrant as a service (or managed cloud) without changing the retrieval code, only the client constructor.
</details>

<details><summary>Which embedding model and why?</summary>

`BAAI/bge-small-en-v1.5`: small (384 dims), strong on retrieval benchmarks, and runs on CPU via fastembed with ONNX, so it costs nothing and needs no GPU. A known limitation: it's English-only. Multilingual support (e.g. `bge-m3`) is on the roadmap for German questions.
</details>

<details><summary>Limitations of pure vector search?</summary>

It misses exact identifiers (article numbers, codes, names), can drift to topically similar but wrong passages, and gives no explanation for its ranking. That's why I combine it with BM25 keyword search and an exact article lookup.
</details>

## ✅ Checklist

- [ ] I can explain embeddings with the "map" analogy.
- [ ] I computed a cosine similarity by hand.
- [ ] I ran the exercise with both embedders and understood the difference.
- [ ] I can describe collection, point, vector and payload in Qdrant.
- [ ] I can name what vector search is bad at.

➡️ Next: [Lesson 05: Hybrid retrieval](05-hybrid-retrieval.md)
