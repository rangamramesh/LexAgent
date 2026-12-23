"""Tests for the hosted-demo pieces: Bedrock provider, streaming API and abuse limits.
No AWS account or network needed: the Bedrock and DynamoDB clients are stubbed."""
import json

import pytest
from fastapi.testclient import TestClient

from lexagent import api
from lexagent.agent.graph import LexAgent, run, stream
from lexagent.config import Settings
from lexagent.limits import DailyCap, RateLimiter
from lexagent.llm import BedrockLLM

from .test_agent import make_llm


# ---------------- Bedrock provider ----------------
class StubBedrock:
    def __init__(self, reject_system=False):
        self.reject_system, self.calls = reject_system, []

    def converse(self, **kw):
        self.calls.append(kw)
        if self.reject_system and "system" in kw:
            raise Exception("ValidationException: This model doesn't support system messages.")
        text = kw["messages"][0]["content"][0]["text"]
        return {"output": {"message": {"role": "assistant", "content": [{"text": f"echo:{len(text)}"}]}}}


def _bedrock_settings(**kw):
    return Settings(llm_provider="bedrock", llm_model="google.gemma-3-12b-it",
                    llm_fast_model="google.gemma-3-4b-it", _env_file=None, **kw)


def test_bedrock_uses_converse_with_system_prompt_and_models():
    stub = StubBedrock()
    llm = BedrockLLM(_bedrock_settings(llm_max_tokens=512), client=stub)
    assert llm.chat("SYS", "hello").startswith("echo:")
    llm.chat("SYS", "grade this", json_mode=True, fast=True)
    main, fast = stub.calls
    assert main["modelId"] == "google.gemma-3-12b-it" and fast["modelId"] == "google.gemma-3-4b-it"
    assert main["system"] == [{"text": "SYS"}]
    assert "single JSON object" in fast["system"][0]["text"]
    assert main["inferenceConfig"] == {"maxTokens": 512, "temperature": 0.0}


def test_bedrock_folds_system_prompt_for_models_without_system_role():
    stub = StubBedrock(reject_system=True)
    llm = BedrockLLM(_bedrock_settings(), client=stub)
    llm.chat("SYS", "q1")
    llm.chat("SYS", "q2")
    # first call: rejected with system, retried folded; second call: goes folded directly
    assert ["system" in c for c in stub.calls] == [True, False, False]
    assert stub.calls[-1]["messages"][0]["content"][0]["text"].startswith("SYS")


def test_bedrock_reraises_unrelated_errors():
    class Boom:
        def converse(self, **kw):
            raise RuntimeError("ThrottlingException: slow down")
    with pytest.raises(RuntimeError, match="Throttling"):
        BedrockLLM(_bedrock_settings(), client=Boom()).chat("SYS", "q")


# ---------------- streaming ----------------
def test_stream_yields_each_step_then_same_result_as_run(retriever, settings):
    g = LexAgent(make_llm()[0], retriever, settings).build()
    events = list(stream("We screen CVs with AI. What applies?", g))
    kinds = [k for k, _ in events]
    assert kinds[-1] == "result" and set(kinds[:-1]) == {"step"}
    assert [d["step"] for k, d in events if k == "step"] == ["route", "retrieve", "grade", "generate", "verify", "finalize"]
    final = events[-1][1]
    expected = run("We screen CVs with AI. What applies?", LexAgent(make_llm()[0], retriever, settings).build())
    assert final["answer"] == expected["answer"] and final["sources"] == expected["sources"]
    assert final["verified"] is True


# ---------------- limits ----------------
def test_rate_limiter_window():
    t = [0.0]
    rl = RateLimiter(2, clock=lambda: t[0])
    assert rl.allow("a") and rl.allow("a") and not rl.allow("a")
    assert rl.allow("b")                     # per client
    t[0] = 61
    assert rl.allow("a")                     # window slides


def test_daily_cap_in_memory_resets_each_day():
    day = ["2026-12-23"]
    cap = DailyCap(2, today=lambda: day[0])
    assert cap.take() and cap.take() and not cap.take()
    day[0] = "2026-12-24"
    assert cap.take()
    assert DailyCap(0).take()                # disabled


class ConditionalCheckFailedException(Exception):
    pass


class StubDynamo:
    def __init__(self):
        self.n = {}

    def update_item(self, **kw):
        day = kw["Key"]["day"]["S"]
        cap = int(kw["ExpressionAttributeValues"][":cap"]["N"])
        if self.n.get(day, 0) >= cap:
            raise ConditionalCheckFailedException("The conditional request failed")
        self.n[day] = self.n.get(day, 0) + 1


def test_daily_cap_dynamodb_is_atomic_counter():
    db = StubDynamo()
    cap = DailyCap(2, table="usage", client=db, today=lambda: "2026-12-23")
    assert [cap.take() for _ in range(3)] == [True, True, False]


# ---------------- API ----------------
@pytest.fixture
def client(monkeypatch, retriever, settings):
    g = LexAgent(make_llm()[0], retriever, settings).build()
    monkeypatch.setattr(api, "stream", lambda q: stream(q, g))
    monkeypatch.setattr(api, "run", lambda q: run(q, g))
    api._limits.cache_clear()
    yield TestClient(api.app)
    api._limits.cache_clear()


def _events(body: str):
    out = []
    for block in body.strip().split("\n\n"):
        ev = dict(line.split(": ", 1) for line in block.splitlines())
        out.append((ev["event"], json.loads(ev["data"])))
    return out


def test_stream_endpoint_sends_sse_steps_and_result(client):
    r = client.post("/ask/stream", json={"question": "CV screening with AI?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r.text)
    assert ev[0][0] == "start" and ev[-1][0] == "result"
    assert "route" in [d.get("step") for k, d in ev if k == "step"]
    assert ev[-1][1]["sources"]


def test_api_rejects_long_questions(client):
    r = client.post("/ask/stream", json={"question": "x" * 2000})
    assert r.status_code == 413


def test_api_rate_limits_per_ip(client, monkeypatch):
    monkeypatch.setattr(api, "get_settings",
                        lambda: Settings(rate_limit_per_minute=1, llm_provider="fake", _env_file=None))
    api._limits.cache_clear()
    h = {"x-forwarded-for": "203.0.113.7"}
    assert client.post("/ask", json={"question": "CV screening?"}, headers=h).status_code == 200
    assert client.post("/ask", json={"question": "CV screening?"}, headers=h).status_code == 429
    assert client.post("/ask", json={"question": "CV screening?"},
                       headers={"x-forwarded-for": "198.51.100.2"}).status_code == 200


def test_stream_reports_agent_failure_in_band(client, monkeypatch):
    def boom(q):
        yield "step", {"step": "route", "ms": 1}
        raise RuntimeError("bedrock down")
    monkeypatch.setattr(api, "stream", boom)
    ev = _events(client.post("/ask/stream", json={"question": "anything?"}).text)
    assert ev[-1][0] == "error" and "bedrock" not in ev[-1][1]["message"]


# ---------------- both run modes ----------------
def test_chat_page_is_served_and_uses_same_origin_api(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert 'data-same-origin="1"' in r.text and "/ask/stream" in r.text


def test_health_reports_local_mode_and_provider(client, monkeypatch):
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    h = client.get("/health").json()
    assert h["mode"] == "local" and h["provider"] and "model" in h


def test_health_reports_aws_mode_on_lambda(client, monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "lexagent-demo-fn")
    assert client.get("/health").json()["mode"] == "aws"


def test_no_rate_limit_by_default_for_local_use():
    assert Settings(_env_file=None).rate_limit_per_minute == 0
    assert Settings(_env_file=None).daily_question_cap == 0


def test_health_reports_cloud_run_mode(client, monkeypatch):
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    monkeypatch.setenv("K_SERVICE", "lexagent")
    assert client.get("/health").json()["mode"] == "gcp"


def test_shared_graph_is_built_only_once(monkeypatch):
    """Regression: setdefault(..., build_graph()) rebuilt the graph (and reopened the embedded
    Qdrant index, which allows one client) on every request after the first."""
    from lexagent.agent import graph as g
    calls = []
    monkeypatch.setattr(g, "_cached", {})
    monkeypatch.setattr(g, "build_graph", lambda: calls.append(1) or object())
    first = g._graph()
    assert g._graph() is first and g._graph() is first
    assert len(calls) == 1
