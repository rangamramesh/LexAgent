from pathlib import Path

import pytest

from lexagent.config import Settings
from lexagent.ingest.chunker import chunk_regulation
from lexagent.retrieval.hybrid import HybridRetriever

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def settings():
    return Settings(embedding_backend="hash", use_reranker=False, llm_provider="fake", _env_file=None)


@pytest.fixture(scope="session")
def chunks():
    out = []
    for reg in ["ai_act", "gdpr"]:
        out += chunk_regulation((FIX / f"{reg}_sample.txt").read_text(), reg)
    return out


@pytest.fixture(scope="session")
def retriever(chunks, settings):
    return HybridRetriever.build(chunks, settings, in_memory=True)
