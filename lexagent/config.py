"""Central configuration. Every value can be overridden with an env var or a .env file."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    # --- LLM -----------------------------------------------------------
    # "ollama" (free, local, default) | "gemini" (Google) | "bedrock" (AWS) | "anthropic" | "fake" (tests)
    llm_provider: str = "ollama"
    llm_model: str = "qwen2.5:7b"          # used for answer synthesis
    llm_fast_model: str = ""               # used for routing/grading; falls back to llm_model
    ollama_base_url: str = "http://localhost:11434"
    anthropic_api_key: str = ""
    llm_temperature: float = 0.0
    llm_timeout: float = 180.0
    llm_max_tokens: int = 2048
    # Amazon Bedrock: credentials come from the environment (Lambda role, AWS profile), never from config.
    bedrock_region: str = ""               # empty = AWS_REGION of the runtime
    # Google Gemini API (AI Studio key). For the free tier, create the key in a Google Cloud
    # project WITHOUT billing; keys from billing-enabled projects are charged as paid tier.
    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    # --- Public API (used when LexAgent runs as a hosted demo) ----------
    cors_origins: str = ""                 # comma-separated; empty = no CORS headers from the app
    max_question_chars: int = 500
    rate_limit_per_minute: int = 0         # per client IP, per instance; 0 = off (the AWS demo sets 5)
    daily_question_cap: int = 0            # 0 = unlimited; >0 needs a counter (DynamoDB table or in-memory)
    usage_table: str = ""                  # DynamoDB table for the daily cap; empty = in-memory counter

    # --- Embeddings / retrieval ---------------------------------------
    # "fastembed" (local ONNX models) | "hash" (dependency-free, tests only)
    embedding_backend: str = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    use_reranker: bool = True
    data_dir: Path = Path("data")
    collection: str = "lexagent"
    top_k_vector: int = 20
    top_k_bm25: int = 20
    top_k_final: int = 6

    # --- Agent ---------------------------------------------------------
    max_retrieval_attempts: int = 3        # corrective-RAG loop cap
    max_generation_attempts: int = 2       # hallucination-check regenerations
    web_search_enabled: bool = False       # needs `pip install lexagent[web]`

    @property
    def fast_model(self) -> str:
        return self.llm_fast_model or self.llm_model

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def chunks_path(self) -> Path:
        return self.data_dir / "chunks.jsonl"

    @property
    def qdrant_path(self) -> Path:
        return self.data_dir / "qdrant"


@lru_cache
def get_settings() -> Settings:
    return Settings()
