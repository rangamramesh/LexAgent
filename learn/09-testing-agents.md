# Lesson 09: Testing agents

🎯 **Goal:** Understand how LexAgent's tests check every path of a non-deterministic AI system in about one second, and write a test yourself.

⏱️ **Time:** 2 hours · **Exercise:** `pytest -q` and your own new test

---

## Step 1: Why testing AI is hard, and the trick

🧠 Real LLMs are **slow** (seconds per call), **cost money**, need a **model or network**, and are **non-deterministic** (the same input can give different output). A normal unit test that calls a real model would be flaky and slow.

**The trick:** separate two questions.

| Question | How to check it |
|---|---|
| "Does my **code** behave correctly given what the model says?" | **Unit tests with a fake LLM** (this lesson). Fast and deterministic. |
| "Is the **model** giving good answers?" | **Evaluation** on a golden dataset (lesson 10). Slower, with scores instead of pass/fail. |

Thanks to dependency injection (lessons 01–02), we can hand the agent a `FakeLLM` whose replies we script. Then we test the **control flow**: does the graph take the right path for each situation?

## Step 2: The test setup (`tests/conftest.py`)

```python
@pytest.fixture(scope="session")
def settings():
    return Settings(embedding_backend="hash", use_reranker=False, llm_provider="fake", _env_file=None)
```

- `hash` embedder: no model download.
- No reranker.
- `_env_file=None`: **ignore your personal `.env`**, so tests behave the same on every machine and in CI.

`chunks` builds chunks from the small files in `tests/fixtures/`. `retriever` builds an **in-memory** Qdrant index. `scope="session"` means each is built once and shared by all tests.

## Step 3: The scripted LLM (`tests/test_agent.py` → `make_llm`)

The fake handler looks at the **system prompt** to know which "role" it's playing, and replies like a real model would:

```python
def handler(system, user, json_mode):
    if "ROUTER" in system:   return json.dumps({"route": "regulatory", ...})
    if "GRADER" in system:   ... "sufficient": state["grades"] >= grade_sufficient_after ...
    if "REWRITER" in system: return json.dumps({"queries": ["Annex III employment recruitment"]})
    if "VERIFIER" in system: ... reject the first draft if verifier_rejects_first ...
    return "CV screening is high-risk [1]. Candidates can ask for human review [2]."   # ANSWER
```

The **knobs** (`grade_sufficient_after`, `out_of_scope`, `verifier_rejects_first`) let each test force a different path. It's the same idea as `learn/exercises/_offline.py`, which you already used in lesson 08.

## Step 4: What each test proves

| Test | Forces | Asserts |
|---|---|---|
| `test_happy_path` | everything OK | Exact path `route→retrieve→grade→generate→verify→finalize`; sources present; disclaimer added |
| `test_corrective_loop_rewrites_then_succeeds` | grader says "not enough" once | Path contains `grade→rewrite→retrieve`; grader called twice |
| `test_verifier_triggers_regeneration` | verifier rejects draft 1 | `generate` runs twice, final answer verified |
| `test_out_of_scope` | router says out of scope | Path is just `route→finalize`; refusal text |
| `test_gives_up_honestly_when_nothing_relevant` | grader never finds anything | Retrieval runs exactly `max_retrieval_attempts` times; answer says "won't guess"; the handler **raises an error if generate is ever called** |

That last trick is worth stealing: `raise AssertionError("should not generate without evidence")` inside the fake proves a step **never happens**.

The other test files:
- `test_chunker.py`: chunking rules, stable ids, HTML parsing (lesson 03)
- `test_retrieval.py`: hybrid search behaviours (lesson 05)
- `test_misc.py`: `parse_json` robustness, the eval harness runs, and the **FastAPI endpoint** works (using `TestClient` and `monkeypatch` to swap in the fake graph)

## Step 5: Continuous Integration (CI)

🔎 `.github/workflows/tests.yml`: on every push and pull request, GitHub starts a fresh Ubuntu machine, installs Python 3.12 and the project, and runs `pytest -q`. Because the tests need no model or key, **CI is free and fast**. The green check on GitHub shows reviewers the project works.

## ▶️ Run it

```bash
pytest -q                          # all 16
pytest -q tests/test_agent.py -v   # -v shows each test name
```

## ✍️ Your turn: write your own test

Add this to `tests/test_agent.py` and make it pass. It checks that when the verifier **always** rejects, the agent stops after `max_generation_attempts` and shows a warning:

```python
def test_verifier_never_satisfied_adds_warning(retriever, settings):
    def handler(system, user, json_mode):
        if "ROUTER" in system:
            return json.dumps({"route": "regulatory", "regulations": [], "sub_questions": ["cv screening"]})
        if "GRADER" in system:
            return json.dumps({"relevant": [1], "sufficient": True})
        if "VERIFIER" in system:
            return json.dumps({"supported": False, "unsupported_claims": ["made-up fine"]})
        return "Some answer [1]."
    res = run("CV screening?", graph(FakeLLM(handler), retriever, settings))
    assert steps(res).count("generate") == settings.max_generation_attempts
    assert "could not confirm" in res["answer"]
```

Then run `pytest -q -k never_satisfied`. When it passes, **break it on purpose** (change `==` to `!=`) to see a failure message, then fix it again.

More ideas: a test that the router's invented regulation `"pizza_act"` is filtered out; a test that `parse_json("[1,2]")` returns the default (a list isn't a dict).

## 💬 Interview corner

<details><summary>How do you test an LLM application?</summary>

Two layers. Deterministic unit and integration tests replace the model with a scripted fake via dependency injection, so I can force every branch (rewrite loop, verifier rejection, out-of-scope, give-up) and assert the exact path, all offline in about a second in CI. Model quality is measured separately with an evaluation harness on a golden set, with metrics like citation recall and faithfulness.
</details>

<details><summary>Isn't mocking the LLM cheating?</summary>

It tests a different thing. Mocks verify my orchestration logic, parsing and error handling, which is where most bugs live. They don't measure answer quality; evals do that. Using both gives fast feedback on code and honest numbers on quality.
</details>

<details><summary>What would you add to the test suite?</summary>

Property-style tests for `parse_json` with random junk; tests for malformed grader output (e.g. passage numbers out of range); prompt-injection tests where a retrieved passage contains instructions; and a small "live" smoke eval, run nightly against the real model, that alerts on regressions.
</details>

## ✅ Checklist

- [ ] I can explain the difference between testing code and evaluating models.
- [ ] I can explain how `make_llm` forces each path.
- [ ] I know what each of the 5 agent tests proves.
- [ ] I wrote and passed my own new test.
- [ ] I can explain what the CI workflow does.

➡️ Next: [Lesson 10: Evaluation](10-evaluation.md)
