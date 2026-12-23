"""Saved embeddings, so an index can be rebuilt without running the embedding model again.

A cache folder holds two files:
  vectors.npy    float32 array, one row per chunk
  manifest.json  the embedding model, the vector size, and a SHA-256 of each chunk's indexed text

Chunking is cheap, so `lexagent ingest` always re-chunks the law texts and then looks each chunk up
here by the hash of its text. A vector is reused only if that exact text was embedded with the same
model; anything new or changed is embedded as usual. A stale cache therefore can't change answers:
at worst it saves no time.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

VECTORS = "vectors.npy"
MANIFEST = "manifest.json"


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load(folder: Path, model: str) -> dict[str, list[float]]:
    """Return {text hash: vector} from `folder`, or {} if it is missing or made with another model."""
    m_path, v_path = folder / MANIFEST, folder / VECTORS
    if not (m_path.exists() and v_path.exists()):
        return {}
    manifest = json.loads(m_path.read_text(encoding="utf-8"))
    if manifest.get("embedding_model") != model:
        print(f"[lexagent] vector cache ignored: made with {manifest.get('embedding_model')}, index uses {model}")
        return {}
    vectors = np.load(v_path)
    hashes = manifest.get("hashes", [])
    if vectors.ndim != 2 or len(vectors) != len(hashes):
        print("[lexagent] vector cache ignored: manifest and vectors.npy don't match")
        return {}
    return {h: row.tolist() for h, row in zip(hashes, vectors)}


def save(folder: Path, model: str, texts: list[str], vectors: list[list[float]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(vectors, dtype=np.float32)
    np.save(folder / VECTORS, arr)
    manifest = {
        "embedding_model": model,
        "dim": int(arr.shape[1]) if arr.ndim == 2 else 0,
        "count": len(texts),
        "hashes": [text_hash(t) for t in texts],
    }
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
