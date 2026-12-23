"""Hybrid retriever: dense vectors (Qdrant) + BM25 keywords, fused with Reciprocal Rank Fusion,
then optionally reranked by a cross-encoder. Supports metadata filters and exact article lookup."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi

from ..config import Settings, get_settings
from ..ingest.chunker import Chunk, load_chunks
from .embeddings import Embedder, get_embedder

TOKEN_RE = re.compile(r"[a-z0-9]+")
ARTICLE_MENTION_RE = re.compile(r"\b(?:art(?:icle)?\.?)\s*(\d+[a-z]?)\b", re.I)
STOP = set("the a an of and or to in for on is are be by with that this as at it from which what do does i we our my".split())


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP]


@dataclass
class Hit:
    chunk: Chunk
    score: float
    sources: tuple[str, ...] = ()   # which retrievers found it: "vector", "bm25", "lookup"


class HybridRetriever:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, client: QdrantClient,
                 s: Settings, reranker=None):
        self.s, self.embedder, self.client, self.reranker = s, embedder, client, reranker
        self.chunks = chunks
        self.by_id = {c.id: c for c in chunks}
        self.bm25 = BM25Okapi([tokenize(c.embed_text()) for c in chunks])

    # ---------- construction ----------
    @classmethod
    def build(cls, chunks: list[Chunk], s: Settings | None = None, in_memory: bool = False,
              cache: dict[str, list[float]] | None = None):
        """Embed and index `chunks`. `cache` ({text hash: vector}, see vector_cache) supplies vectors
        for chunks whose text was embedded before; only the rest go through the model. The model is
        loaded either way, because questions are embedded with it at query time."""
        from . import vector_cache

        s = s or get_settings()
        emb = get_embedder(s)
        client = QdrantClient(":memory:") if in_memory else QdrantClient(path=str(s.qdrant_path))
        if client.collection_exists(s.collection):
            client.delete_collection(s.collection)
        client.create_collection(
            s.collection, vectors_config=models.VectorParams(size=emb.dim, distance=models.Distance.COSINE)
        )
        texts = [c.embed_text() for c in chunks]
        cache = cache or {}
        vectors = [cache.get(vector_cache.text_hash(t)) for t in texts]
        if any(v is not None and len(v) != emb.dim for v in vectors):
            print("[lexagent] vector cache ignored: vector size differs from the model")
            vectors = [None] * len(texts)
        todo = [i for i, v in enumerate(vectors) if v is None]
        if todo:
            for i, v in zip(todo, emb.embed([texts[i] for i in todo])):
                vectors[i] = v
        print(f"  vectors: {len(texts) - len(todo)} reused from cache, {len(todo)} embedded")
        client.upload_points(
            s.collection,
            points=[
                models.PointStruct(id=c.id, vector=v, payload={"regulation": c.regulation, "kind": c.kind, "ref": c.ref})
                for c, v in zip(chunks, vectors)
            ],
        )
        r = cls(chunks, emb, client, s, _load_reranker(s))
        r.vectors = vectors
        return r

    @classmethod
    def load(cls, s: Settings | None = None):
        s = s or get_settings()
        if not s.chunks_path.exists():
            raise FileNotFoundError("No index found. Run `lexagent ingest` first.")
        chunks = load_chunks(s.chunks_path)
        return cls(chunks, get_embedder(s), QdrantClient(path=str(_writable_copy(s.qdrant_path))), s,
                   _load_reranker(s))

    # ---------- search ----------
    def _vector(self, query: str, regs: list[str] | None, k: int) -> list[str]:
        flt = None
        if regs:
            flt = models.Filter(must=[models.FieldCondition(key="regulation", match=models.MatchAny(any=regs))])
        res = self.client.query_points(self.s.collection, query=self.embedder.embed_query(query),
                                       query_filter=flt, limit=k)
        return [str(p.id) for p in res.points]

    def _bm25(self, query: str, regs: list[str] | None, k: int) -> list[str]:
        scores = self.bm25.get_scores(tokenize(query))
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        out = []
        for i in order:
            if scores[i] <= 0 or len(out) >= k:
                break
            if not regs or self.chunks[i].regulation in regs:
                out.append(self.chunks[i].id)
        return out

    def lookup(self, query: str, regs: list[str] | None) -> list[str]:
        """Exact hit when the user names an article ("Art. 22 GDPR")."""
        refs = {m.group(1).lower() for m in ARTICLE_MENTION_RE.finditer(query)}
        return [c.id for c in self.chunks
                if c.kind == "article" and c.ref.lower() in refs and (not regs or c.regulation in regs)]

    def search(self, query: str, regulations: list[str] | None = None, k: int | None = None,
               rerank: bool = True) -> list[Hit]:
        k = k or self.s.top_k_final
        regs = [r for r in (regulations or []) if r] or None
        ranked = {
            "vector": self._vector(query, regs, self.s.top_k_vector),
            "bm25": self._bm25(query, regs, self.s.top_k_bm25),
        }
        fused: dict[str, float] = {}
        found: dict[str, set[str]] = {}
        for name, ids in ranked.items():
            for rank, cid in enumerate(ids):
                fused[cid] = fused.get(cid, 0.0) + 1.0 / (60 + rank)    # RRF, k=60
                found.setdefault(cid, set()).add(name)
        for cid in self.lookup(query, regs):                            # explicit mentions win
            fused[cid] = fused.get(cid, 0.0) + 1.0
            found.setdefault(cid, set()).add("lookup")

        cands = sorted(fused, key=fused.get, reverse=True)[: max(k * 3, 15)]
        hits = [Hit(self.by_id[c], fused[c], tuple(sorted(found[c]))) for c in cands if c in self.by_id]
        if rerank and self.reranker and hits:
            scores = list(self.reranker.rerank(query, [h.chunk.embed_text() for h in hits]))
            for h, sc in zip(hits, scores):
                h.score = float(sc) + (10.0 if "lookup" in h.sources else 0.0)
            hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


def _writable_copy(path: Path) -> Path:
    """Embedded Qdrant needs a writable folder (it takes a lock file). On AWS Lambda the image is
    read-only, so the prebuilt index is copied to /tmp once per cold start; it is only a few MB."""
    if not path.exists() or os.access(path, os.W_OK):
        return path
    tmp = Path(tempfile.gettempdir()) / "lexagent-qdrant"
    if not tmp.exists():
        shutil.copytree(path, tmp)
    return tmp


def _load_reranker(s: Settings):
    if not s.use_reranker or s.embedding_backend == "hash":
        return None
    try:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        return TextCrossEncoder(model_name=s.reranker_model)
    except Exception as e:  # reranker is an optimisation, never a hard dependency
        print(f"[lexagent] reranker disabled: {e}")
        return None
