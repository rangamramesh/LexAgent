# Lesson 01: The Python toolkit you need for this repo

🎯 **Goal:** You can read any file in LexAgent without getting stuck on *Python syntax*. Later lessons can then focus on *AI ideas*.

⏱️ **Time:** 3–4 hours · **Before this:** Python basics (variables, functions, lists, dicts, loops)

You already know basic Python. Real projects use about 15 extra features again and again. This lesson teaches exactly the ones LexAgent uses, each with an example from this repo.

> ✍️ For every step: open a Python shell (`python`) or a scratch file `scratch.py`, **type** the example, and run it.

---

## Step 1: Virtual environments and `pip install -e`

🧠 **Concept.** Every project needs specific package versions. A **virtual environment** (`.venv`) is a private folder of packages for one project, so projects don't clash.

```bash
python -m venv .venv            # create the box
source .venv/bin/activate       # step into it (Windows: .venv\Scripts\activate)
pip install -e ".[dev]"         # install THIS project + extras named "dev"
```

- `-e` means **editable**: Python uses your files directly, so your code changes take effect immediately without reinstalling.
- `".[dev]"` means "this folder (`.`), plus the optional group `dev`".

🔎 **In the code:** open `pyproject.toml`. Find:
- `dependencies = [...]`: what always gets installed (langgraph, qdrant-client, fastapi …)
- `[project.optional-dependencies]`: extras like `ui = ["streamlit"]` and `dev = ["pytest"]`
- `[project.scripts] lexagent = "lexagent.cli:main"`: this creates the `lexagent` command in your terminal. Running `lexagent` calls the `main()` function in `lexagent/cli.py`.

✍️ **Your turn:** run `pip list | grep -i langgraph` (Windows: `pip list | findstr langgraph`). What version is installed?

---

## Step 2: Packages, modules and imports

🧠 A **module** is a `.py` file. A **package** is a folder of modules with an `__init__.py` file.

```
lexagent/              <- package
├── __init__.py        <- runs when you `import lexagent`
├── config.py          <- module: lexagent.config
└── agent/             <- sub-package
    ├── __init__.py
    └── graph.py       <- module: lexagent.agent.graph
```

Two import styles appear in the repo:

```python
from lexagent.config import Settings         # absolute: full path from the top
from ..config import Settings                 # relative: ".." = one package up (used inside lexagent/)
from . import prompts as P                    # "." = this package; "as P" = short nickname
```

🔎 **In the code:** `lexagent/agent/graph.py` begins with `from ..config import Settings, get_settings`. The `..` goes from `agent/` up to `lexagent/`, then into `config.py`.

✍️ **Your turn:** in a Python shell, run `from lexagent.agent import prompts as P` and then `print(P.ROUTER)`.

---

## Step 3: Type hints

🧠 Type hints label what kind of value a variable or function expects. **Python does not enforce them.** They exist for humans and editors. They make code much easier to read.

```python
def recall(expected: list[str], got: list[str]) -> float | None:
    ...
```

Read it as: "takes two lists of strings and returns a float **or** None."

| Hint | Meaning |
|---|---|
| `str`, `int`, `float`, `bool` | basic types |
| `list[str]` | a list of strings |
| `dict[str, float]` | a dict with string keys and float values |
| `float \| None` | either a float or None |
| `tuple[str, ...]` | a tuple of any number of strings |
| `Any` | anything at all |

You'll see `from __future__ import annotations` at the top of most files. It lets Python read the hints lazily. You can ignore it; just know it's harmless.

🔎 **In the code:** `evals/run_eval.py` → `def recall(expected: list[str], got: list[str]) -> float | None:`. Read the body. Why can it return `None`? (Answer: when `expected` is empty, recall isn't defined.)

---

## Step 4: f-strings, comprehensions and the walrus `:=`

**f-strings** put values inside text:

```python
name, n = "GDPR", 22
print(f"{name}, Art. {n}")           # GDPR, Art. 22
print(f"{3.14159:.2f}")              # 3.14   (format spec after the colon)
print(f"{'left':<10}|")              # 'left      |'  (< = pad to width 10)
```

**List and dict comprehensions** build collections in one line:

```python
nums = [1, 2, 3, 4]
squares = [x * x for x in nums]                 # [1, 4, 9, 16]
evens = [x for x in nums if x % 2 == 0]         # [2, 4]
by_id = {c.id: c for c in chunks}               # dict: id -> chunk
```

🔎 **In the code:** `lexagent/agent/graph.py`, in `grade()`:

```python
relevant = st.get("relevant", []) + [d for i, d in enumerate(docs, 1) if i in idx]
```

Read it slowly: "for each document `d`, numbered from 1 (`enumerate(docs, 1)`), keep it if its number is in `idx`." Then add those to the documents already marked relevant.

**The walrus `:=`** assigns *and* tests in one go. It's used in `chunker.py`:

```python
if (m := CHAPTER_RE.match(ln)):      # store the match in m, AND check it isn't None
    chapter = m.group(1)
```

✍️ **Your turn:** write a comprehension that turns `["gdpr", "ai_act"]` into `{"gdpr": 4, "ai_act": 6}` (the length of each word).

---

## Step 5: Dataclasses

🧠 A **dataclass** is a class whose main job is to *hold data*. Python writes `__init__` and `__repr__` for you.

```python
from dataclasses import dataclass

@dataclass
class Hit:
    citation: str
    score: float
    sources: tuple[str, ...] = ()     # default value

h = Hit("GDPR, Art. 22", 0.83)
print(h)            # Hit(citation='GDPR, Art. 22', score=0.83, sources=())
print(h.score)      # 0.83
```

- `@dataclass(frozen=True)` makes it **read-only** after creation. `lexagent/ingest/sources.py` uses this for `Source`.
- `__post_init__` runs right after creation. `Chunk` uses it to compute its `id`.
- `@property` makes a method look like an attribute: `chunk.citation` (no brackets) actually runs a function.

🔎 **In the code:** open `lexagent/ingest/chunker.py` and read `class Chunk`. Find:
1. the fields (`regulation`, `kind`, `ref`, …)
2. `__post_init__`, which builds a **stable id** from regulation + kind + ref + part
3. `citation`, a property that builds text like `"AI Act, Art. 6"`

---

## Step 6: TypedDict and Protocol

🧠 **TypedDict** is a normal `dict` with documented keys. LangGraph uses dicts for state, so LexAgent describes its state with a TypedDict:

```python
from typing import TypedDict

class Source(TypedDict, total=False):   # total=False: every key is optional
    citation: str
    text: str

s: Source = {"citation": "GDPR, Art. 22", "text": "..."}   # still just a dict
print(s["citation"])
```

🧠 **Protocol** describes "anything that has these methods", which is called *duck typing*: "if it quacks like a duck…"

```python
from typing import Protocol

class LLM(Protocol):
    def chat(self, system: str, user: str, *, json_mode: bool = False, fast: bool = False) -> str: ...
```

Any class with a matching `chat` method counts as an `LLM`, with no inheritance needed. That's how `OllamaLLM`, `AnthropicLLM` and `FakeLLM` can be swapped freely. This is **the single most important design idea for testing AI code** (lesson 09).

🔎 **In the code:** `lexagent/agent/state.py` (TypedDicts) and `lexagent/llm.py` (Protocol + three classes that satisfy it).

> The `*` in `chat(self, system, user, *, json_mode=False)` means everything after it **must be passed by name**: `chat("sys", "hi", json_mode=True)`. It prevents mistakes like passing `True` in the wrong position.

---

## Step 7: Classes, `@classmethod` and `@lru_cache`

```python
class HybridRetriever:
    def __init__(self, chunks, embedder, client, s, reranker=None):
        self.chunks = chunks          # normal constructor

    @classmethod
    def build(cls, chunks, s=None, in_memory=False):
        ...                           # do expensive setup work
        return cls(chunks, emb, client, s, reranker)   # then call the constructor
```

A **classmethod** is an alternative constructor. `HybridRetriever.build(...)` creates a new index; `HybridRetriever.load(...)` opens an existing one. Both return a `HybridRetriever`.

`@lru_cache` remembers a function's result, so the second call is instant:

```python
from functools import lru_cache

@lru_cache
def get_settings():
    print("reading .env ...")
    return Settings()

get_settings()   # prints, reads the file
get_settings()   # returns the same object; nothing printed
```

🔎 **In the code:** `lexagent/config.py` → `get_settings()`.

---

## Step 8: Settings from environment variables (pydantic-settings)

🧠 Good apps never hard-code things like model names or API keys. They read them from **environment variables** or a `.env` file.

```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    llm_model: str = "qwen2.5:7b"     # default
    top_k_final: int = 6

s = Settings()
```

If your `.env` file contains `LLM_MODEL=llama3.2:3b`, then `s.llm_model` becomes `"llama3.2:3b"`. Pydantic also **converts types**: `TOP_K_FINAL=10` (text) becomes the int `10`.

🔎 **In the code:** read all of `lexagent/config.py`, then `.env.example`. Match each env var to its field.

✍️ **Your turn:**
```python
from lexagent.config import Settings
print(Settings(top_k_final=3, _env_file=None).top_k_final)   # 3: keyword args beat defaults
```

---

## Step 9: Regular expressions (just enough)

🧠 A **regex** is a pattern for finding text. LexAgent uses them to spot "Article 6", "Art. 22", "(47)" and so on.

```python
import re
ARTICLE_RE = re.compile(r"^Article\s+(\d+[a-z]?)\s*$")
m = ARTICLE_RE.match("Article 6a")
print(m.group(1))          # '6a'
```

| Piece | Means |
|---|---|
| `^` / `$` | start / end of the line |
| `\s+` | one or more spaces |
| `\d+` | one or more digits |
| `[a-z]?` | optionally one lowercase letter |
| `( … )` | **capture** this part; get it with `.group(1)` |
| `re.I` | ignore upper/lower case |

🔎 **In the code:** `lexagent/retrieval/hybrid.py` → `ARTICLE_MENTION_RE` finds "Art. 22" or "article 22" in a user's *question*. Test it:

```python
from lexagent.retrieval.hybrid import ARTICLE_MENTION_RE
print([m.group(1) for m in ARTICLE_MENTION_RE.finditer("Compare Art. 22 and article 35")])
```

> Tip: practise regex at https://regex101.com (choose the Python flavour).

---

## Step 10: Files, JSON and JSONL with `pathlib`

```python
from pathlib import Path
import json

p = Path("data") / "chunks.jsonl"      # "/" joins paths on every OS
p.parent.mkdir(parents=True, exist_ok=True)

# JSONL = one JSON object per line. Easy to append to and stream.
with p.open("w", encoding="utf-8") as f:
    f.write(json.dumps({"id": 1, "text": "hello"}) + "\n")

rows = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
```

🔎 **In the code:** `save_chunks` / `load_chunks` in `chunker.py`, and `evals/golden.jsonl` (open it: one question per line).

---

## Step 11: Calling web APIs with `httpx`

🧠 LLMs are usually reached over HTTP: you **POST** some JSON and get JSON back.

```python
import httpx
r = httpx.post("http://localhost:11434/api/chat", json={"model": "qwen2.5:7b", "messages": [...]})
r.raise_for_status()          # raise an error if status is 4xx/5xx
data = r.json()               # parse the JSON reply into a dict
```

🔎 **In the code:** `OllamaLLM.chat` in `lexagent/llm.py`. Notice how it catches `httpx.ConnectError` and replaces it with a **friendly** message telling you to install Ollama. Good engineers turn confusing errors into helpful ones.

---

## Step 12: pytest basics

🧠 A **test** is a function starting with `test_` that uses `assert`. pytest finds and runs them all.

```python
def add(a, b): return a + b

def test_add():
    assert add(2, 3) == 5
```

**Fixtures** are shared setup. A test asks for one by naming it as a parameter:

```python
# tests/conftest.py
@pytest.fixture(scope="session")        # build once for the whole test run
def retriever(chunks, settings): ...

# tests/test_retrieval.py
def test_regulation_filter(retriever):  # pytest passes the fixture in automatically
    ...
```

```bash
pytest -q                     # run all tests quietly
pytest -q tests/test_chunker.py      # one file
pytest -q -k lookup           # only tests with "lookup" in the name
pytest -x                     # stop at first failure
```

✍️ **Your turn:** break something on purpose. In `chunker.py`, change `"Art."` to `"Article"` inside `citation`. Run `pytest -q` and read the failures. Then undo it with `git checkout -- lexagent/ingest/chunker.py`.

---

## 💬 Interview corner

<details><summary>Why do you use a Protocol for the LLM instead of calling Ollama directly?</summary>

So the rest of the code depends only on a `chat()` method, not on a vendor. I can swap Ollama for Anthropic with one setting, and in tests I plug in a `FakeLLM` that returns scripted answers. My tests then run in about a second with no model, no network and no cost, and they're deterministic.
</details>

<details><summary>How do you manage configuration and secrets?</summary>

All settings live in one `Settings` class (pydantic-settings) with safe defaults. Values come from environment variables or a `.env` file, which is git-ignored. Only `.env.example` is committed. Secrets like `ANTHROPIC_API_KEY` are never in code.
</details>

<details><summary>Why dataclasses for chunks but TypedDicts for agent state?</summary>

A `Chunk` is a fixed record with behaviour (`citation`, `embed_text`), so a dataclass fits. LangGraph state must be a dict that nodes update partially, so a TypedDict documents the keys while staying a plain dict.
</details>

## ✅ Checklist

- [ ] I can create and activate a virtual environment and explain `pip install -e`.
- [ ] I can read `list[str] | None`, `@dataclass`, `@property`, `TypedDict`, `Protocol`.
- [ ] I can explain what `get_settings()` and `.env` do.
- [ ] I can write a regex that captures a number, and a list comprehension with a filter.
- [ ] I ran `pytest -q`, broke a test on purpose and fixed it.

➡️ Next: [Lesson 02: LLMs and prompts](02-llms-and-prompts.md)
