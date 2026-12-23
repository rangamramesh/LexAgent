"""Gemini provider with HTTP faked through httpx.MockTransport: no key or network needed."""
import json

import httpx
import pytest

from lexagent.config import Settings
from lexagent.llm import GeminiLLM, get_llm


def _settings(**kw):
    return Settings(llm_provider="gemini", llm_model="gemini-3.5-flash-lite", llm_fast_model="gemini-3.1-flash-lite",
                    gemini_api_key="test-key", llm_max_tokens=700, _env_file=None, **kw)


def _ok(text, thought=None):
    parts = ([{"text": thought, "thought": True}] if thought else []) + [{"text": text}]
    return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": parts}}]})


def _client(handler):
    return httpx.Client(base_url="https://generativelanguage.googleapis.com/v1beta", transport=httpx.MockTransport(handler))


def test_request_shape_models_and_key_header():
    seen = []

    def handler(req):
        seen.append((req.url.path, req.headers.get("x-goog-api-key"), json.loads(req.content)))
        return _ok('{"route": "regulatory"}')

    llm = GeminiLLM(_settings(), client=_client(handler), sleep=lambda s: None)
    assert llm.chat("SYS", "q", json_mode=True, fast=True) == '{"route": "regulatory"}'
    llm.chat("SYS", "answer please")
    (p1, key, b1), (p2, _, b2) = seen
    assert p1.endswith("/models/gemini-3.1-flash-lite:generateContent")
    assert p2.endswith("/models/gemini-3.5-flash-lite:generateContent")
    assert key == "test-key" and "key=" not in p1          # key travels in a header, not the URL
    assert b1["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert b1["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseMimeType" not in b2["generationConfig"]
    assert b2["generationConfig"]["maxOutputTokens"] == 700


def test_thought_parts_are_not_returned():
    llm = GeminiLLM(_settings(), client=_client(lambda r: _ok("final", thought="private reasoning")), sleep=lambda s: None)
    assert llm.chat("SYS", "q") == "final"


def test_retries_rate_limits_with_backoff_then_succeeds():
    calls, waits = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, json={"error": {"code": 429}}) if len(calls) < 3 else _ok("ok")

    llm = GeminiLLM(_settings(), client=_client(handler), sleep=waits.append)
    assert llm.chat("SYS", "q") == "ok"
    assert waits == [2.0, 4.0]


def test_gives_up_after_retries():
    llm = GeminiLLM(_settings(), client=_client(lambda r: httpx.Response(429)), sleep=lambda s: None)
    with pytest.raises(httpx.HTTPStatusError):
        llm.chat("SYS", "q")


def test_blocked_prompt_returns_empty_text():
    llm = GeminiLLM(_settings(), client=_client(lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})),
                    sleep=lambda s: None)
    assert llm.chat("SYS", "q") == ""


def test_missing_key_gives_clear_error():
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_llm(Settings(llm_provider="gemini", _env_file=None))
