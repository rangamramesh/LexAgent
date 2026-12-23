from dataclasses import replace

import pytest

from lexagent.retrieval import hybrid, vector_cache
from lexagent.retrieval.embeddings import HashEmbedder
from lexagent.retrieval.hybrid import HybridRetriever


class CountingEmbedder(HashEmbedder):
    def __init__(self):
        super().__init__()
        self.embedded = 0

    def embed(self, texts):
        self.embedded += len(texts)
        return super().embed(texts)


@pytest.fixture
def spy(monkeypatch):
    emb = CountingEmbedder()
    monkeypatch.setattr(hybrid, "get_embedder", lambda s: emb)
    return emb


def _ids(r, q):
    return [h.chunk.id for h in r.search(q, k=5)]


def test_saved_vectors_are_reused_and_give_identical_results(tmp_path, chunks, settings, spy):
    first = HybridRetriever.build(chunks, settings, in_memory=True)
    vector_cache.save(tmp_path, settings.embedding_model, [c.embed_text() for c in chunks], first.vectors)
    assert spy.embedded == len(chunks)

    spy.embedded = 0
    cache = vector_cache.load(tmp_path, settings.embedding_model)
    second = HybridRetriever.build(chunks, settings, in_memory=True, cache=cache)
    assert spy.embedded == 0
    q = "Is a CV screening tool high-risk?"
    assert _ids(second, q) == _ids(first, q)


def test_only_changed_chunks_are_embedded(tmp_path, chunks, settings, spy):
    first = HybridRetriever.build(chunks, settings, in_memory=True)
    vector_cache.save(tmp_path, settings.embedding_model, [c.embed_text() for c in chunks], first.vectors)
    changed = [replace(chunks[0], text=chunks[0].text + " amended")] + chunks[1:]

    spy.embedded = 0
    HybridRetriever.build(changed, settings, in_memory=True,
                          cache=vector_cache.load(tmp_path, settings.embedding_model))
    assert spy.embedded == 1


def test_cache_from_another_model_is_ignored(tmp_path, chunks, settings, spy):
    first = HybridRetriever.build(chunks, settings, in_memory=True)
    vector_cache.save(tmp_path, "some/other-model", [c.embed_text() for c in chunks], first.vectors)
    assert vector_cache.load(tmp_path, settings.embedding_model) == {}
    assert vector_cache.load(tmp_path / "missing", settings.embedding_model) == {}


def test_cache_with_wrong_vector_size_is_ignored(chunks, settings, spy):
    texts = [c.embed_text() for c in chunks]
    bad = {vector_cache.text_hash(t): [0.1, 0.2] for t in texts}
    spy.embedded = 0
    HybridRetriever.build(chunks, settings, in_memory=True, cache=bad)
    assert spy.embedded == len(chunks)
