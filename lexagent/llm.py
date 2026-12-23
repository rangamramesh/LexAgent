"""Thin LLM abstraction: Ollama (free/local), Gemini, Bedrock, Anthropic, or a scripted fake for tests."""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Protocol

import httpx

from .config import Settings, get_settings


class LLM(Protocol):
    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str: ...


class OllamaLLM:
    def __init__(self, s: Settings):
        self.s = s
        self.client = httpx.Client(base_url=s.ollama_base_url, timeout=s.llm_timeout)

    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str:
        body: dict[str, Any] = {
            "model": self.s.fast_model if fast else self.s.llm_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "options": {"temperature": self.s.llm_temperature},
        }
        if json_mode:
            body["format"] = "json"
        try:
            r = self.client.post("/api/chat", json=body)
        except httpx.ConnectError as e:  # friendlier than a stack trace
            raise RuntimeError(
                f"Cannot reach Ollama at {self.s.ollama_base_url}. Install it from https://ollama.com, "
                f"then run `ollama pull {body['model']}`."
            ) from e
        r.raise_for_status()
        return r.json()["message"]["content"]


class AnthropicLLM:
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, s: Settings):
        if not s.anthropic_api_key:
            raise RuntimeError("LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY (API credits are separate from a Claude subscription).")
        self.s = s
        self.client = httpx.Client(timeout=s.llm_timeout)

    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str:
        if json_mode:
            system += "\n\nRespond with a single JSON object and nothing else."
        r = self.client.post(
            self.URL,
            headers={"x-api-key": self.s.anthropic_api_key, "anthropic-version": "2023-06-01"},
            json={
                "model": self.s.fast_model if fast else self.s.llm_model,
                "max_tokens": 2048,
                "temperature": self.s.llm_temperature,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])


class BedrockLLM:
    """Amazon Bedrock through the model-agnostic Converse API.

    Credentials come from the standard AWS chain (the Lambda execution role in production,
    an AWS profile locally), so no key ever lives in config. Some open models reject a
    separate system prompt; for those the system text is folded into the user turn.
    """

    def __init__(self, s: Settings, client: Any | None = None):
        self.s = s
        if client is None:
            import boto3
            from botocore.config import Config
            kw = {"region_name": s.bedrock_region} if s.bedrock_region else {}
            client = boto3.client("bedrock-runtime", config=Config(read_timeout=s.llm_timeout,
                                                                    retries={"max_attempts": 3, "mode": "adaptive"}), **kw)
        self.client = client
        self._no_system: set[str] = set()   # models that refused a system prompt

    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str:
        model = self.s.fast_model if fast else self.s.llm_model
        if json_mode:
            system += "\n\nRespond with a single JSON object and nothing else."
        req: dict[str, Any] = {
            "modelId": model,
            "inferenceConfig": {"maxTokens": self.s.llm_max_tokens, "temperature": self.s.llm_temperature},
        }
        if model not in self._no_system:
            try:
                return self._text(self.client.converse(
                    **req, system=[{"text": system}],
                    messages=[{"role": "user", "content": [{"text": user}]}]))
            except Exception as e:  # botocore ValidationException when the model has no system role
                if "system" not in str(e).lower():
                    raise
                self._no_system.add(model)
        return self._text(self.client.converse(
            **req, messages=[{"role": "user", "content": [{"text": f"{system}\n\n---\n\n{user}"}]}]))

    @staticmethod
    def _text(resp: dict) -> str:
        return "".join(b.get("text", "") for b in resp["output"]["message"]["content"])


class GeminiLLM:
    """Google Gemini API (generateContent over REST, API key in a header).

    JSON steps use responseMimeType=application/json, so the model returns a bare object.
    Free-tier keys have low per-minute limits and one LexAgent question makes several calls,
    so 429/503 responses are retried with backoff instead of failing the whole question.
    """

    RETRY_STATUS = {429, 500, 503}

    def __init__(self, s: Settings, client: httpx.Client | None = None, sleep: Callable[[float], None] | None = None):
        if not s.gemini_api_key:
            raise RuntimeError("LLM_PROVIDER=gemini needs GEMINI_API_KEY (create one at https://aistudio.google.com/apikey).")
        self.s = s
        self.client = client or httpx.Client(base_url=s.gemini_base_url, timeout=s.llm_timeout)
        import time
        self.sleep = sleep or time.sleep

    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str:
        model = self.s.fast_model if fast else self.s.llm_model
        gen: dict[str, Any] = {"temperature": self.s.llm_temperature, "maxOutputTokens": self.s.llm_max_tokens}
        if json_mode:
            gen["responseMimeType"] = "application/json"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": gen}
        delay = 2.0
        for attempt in range(4):
            r = self.client.post(f"/models/{model}:generateContent", json=body,
                                 headers={"x-goog-api-key": self.s.gemini_api_key})
            if r.status_code not in self.RETRY_STATUS or attempt == 3:
                break
            self.sleep(delay)
            delay *= 2
        r.raise_for_status()
        cands = r.json().get("candidates") or []
        if not cands:      # blocked prompt: let the agent fall back to its safe defaults
            return ""
        parts = (cands[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))


class FakeLLM:
    """Deterministic LLM for tests: `handler(system, user, json_mode)` returns the reply."""

    def __init__(self, handler: Callable[[str, str, bool], str]):
        self.handler = handler
        self.calls: list[tuple[str, str]] = []

    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str:
        self.calls.append((system, user))
        return self.handler(system, user, json_mode)


def get_llm(s: Settings | None = None) -> LLM:
    s = s or get_settings()
    if s.llm_provider == "ollama":
        return OllamaLLM(s)
    if s.llm_provider == "anthropic":
        return AnthropicLLM(s)
    if s.llm_provider == "bedrock":
        return BedrockLLM(s)
    if s.llm_provider == "gemini":
        return GeminiLLM(s)
    raise ValueError(f"Unknown LLM_PROVIDER {s.llm_provider!r}")


def parse_json(text: str, default: dict | None = None) -> dict:
    """Best-effort JSON extraction: tolerates code fences and chatter around the object."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        out = json.loads(text)
        return out if isinstance(out, dict) else (default or {})
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return dict(default or {})
