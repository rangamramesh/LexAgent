import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from lexagent import api
from lexagent.llm import FakeLLM, parse_json

from .test_agent import graph, make_llm

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))
import run_eval  # noqa: E402


def test_parse_json_tolerates_fences_and_chatter():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": 2} hope that helps') == {"a": 2}
    assert parse_json("nope", {"d": 0}) == {"d": 0}


def test_eval_harness_runs_both_systems(retriever, settings):
    llm, _ = make_llm()
    items = [{"id": "t1", "question": "CV screening AI rules?", "expected": ["AI Act, Annex III"]},
             {"id": "t2", "question": "pizza?", "expected": [], "out_of_scope": True}]
    results = [run_eval.evaluate(s, items, llm, retriever, settings, use_judge=True) for s in ("naive", "agentic")]
    agentic = results[1]["summary"]
    assert agentic["context_recall"] == 1.0
    assert "| agentic |" in run_eval.to_markdown(results)


def test_api_ask(monkeypatch, retriever, settings):
    llm, _ = make_llm()
    g = graph(llm, retriever, settings)
    monkeypatch.setattr(api, "run", lambda q: g.invoke({"question": q, "trace": []}))
    client = TestClient(api.app)
    r = client.post("/ask", json={"question": "CV screening obligations?"})
    assert r.status_code == 200
    body = r.json()
    assert body["sources"] and body["trace"][0]["step"] == "route"
