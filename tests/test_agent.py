"""End-to-end graph tests with a scripted LLM: no model or network needed."""
import json
import re

from lexagent.agent.graph import LexAgent, run
from lexagent.llm import FakeLLM


def _passages(user):
    return re.findall(r"^\[(\d+)\] ([^|]+?) \|", user, flags=re.M)


def make_llm(*, grade_sufficient_after=1, out_of_scope=False, verifier_rejects_first=False):
    state = {"grades": 0, "verifies": 0}

    def handler(system, user, json_mode):
        if "ROUTER" in system:
            if out_of_scope:
                return json.dumps({"route": "out_of_scope", "regulations": [], "sub_questions": []})
            return json.dumps({"route": "regulatory", "regulations": ["ai_act", "gdpr"],
                               "sub_questions": ["Is CV screening AI high-risk?", "GDPR automated decisions"]})
        if "GRADER" in system:
            state["grades"] += 1
            rel = [int(n) for n, cite in _passages(user) if "Annex III" in cite or "Art. 22" in cite]
            return json.dumps({"relevant": rel, "sufficient": state["grades"] >= grade_sufficient_after})
        if "REWRITER" in system:
            return json.dumps({"queries": ["Annex III employment recruitment"], "regulations": []})
        if "VERIFIER" in system:
            state["verifies"] += 1
            if verifier_rejects_first and state["verifies"] == 1:
                return json.dumps({"supported": False, "unsupported_claims": ["fines of 100M"]})
            return json.dumps({"supported": True, "unsupported_claims": []})
        # ANSWER: cite the first two sources
        n = len(_passages(user))
        return "CV screening is high-risk [1]. Candidates can ask for human review [2]." if n >= 2 else "Only [1]."

    return FakeLLM(handler), state


def graph(llm, retriever, settings):
    return LexAgent(llm, retriever, settings).build()


def steps(result):
    return [t["step"] for t in result["trace"]]


def test_happy_path(retriever, settings):
    llm, _ = make_llm()
    res = run("We screen CVs with AI. What do the AI Act and GDPR require?", graph(llm, retriever, settings))
    assert steps(res) == ["route", "retrieve", "grade", "generate", "verify", "finalize"]
    assert res["sources"] and all("[" not in s["citation"] for s in res["sources"])
    assert "not legal advice" in res["answer"]


def test_corrective_loop_rewrites_then_succeeds(retriever, settings):
    llm, st = make_llm(grade_sufficient_after=2)
    res = run("hiring bots?", graph(llm, retriever, settings))
    assert steps(res)[:5] == ["route", "retrieve", "grade", "rewrite", "retrieve"]
    assert st["grades"] == 2


def test_verifier_triggers_regeneration(retriever, settings):
    llm, st = make_llm(verifier_rejects_first=True)
    res = run("CV screening obligations?", graph(llm, retriever, settings))
    assert steps(res).count("generate") == 2 and st["verifies"] == 2
    assert res["verified"]


def test_out_of_scope(retriever, settings):
    llm, _ = make_llm(out_of_scope=True)
    res = run("Best pizza in Berlin?", graph(llm, retriever, settings))
    assert steps(res) == ["route", "finalize"]
    assert "EU tech regulation" in res["answer"]


def test_gives_up_honestly_when_nothing_relevant(retriever, settings):
    def handler(system, user, json_mode):
        if "ROUTER" in system:
            return json.dumps({"route": "regulatory", "regulations": [], "sub_questions": ["x"]})
        if "GRADER" in system:
            return json.dumps({"relevant": [], "sufficient": False})
        if "REWRITER" in system:
            return json.dumps({"queries": ["y"]})
        raise AssertionError("should not generate without evidence")
    res = run("Unanswerable?", graph(FakeLLM(handler), retriever, settings))
    assert steps(res).count("retrieve") == settings.max_retrieval_attempts
    assert "won't guess" in res["answer"]
