# 🎓 Learn Agentic AI Engineering with LexAgent

**A step-by-step course that takes you from "I know Python basics" to "I can build, explain and extend an agentic AI system in an interview."**

You'll learn by studying one real, working project: this repository. Every lesson explains a concept in plain language, shows you exactly where it lives in the code, has you run it, and ends with interview questions about it.

---

## Who this is for

- You know **Python basics**: variables, `if`, loops, functions, lists and dicts.
- You have **not** built an AI or LLM application before.
- You want a job as an **AI Engineer / Agentic AI Engineer**, and you need to *understand* this project well enough to talk about it with confidence.

## What you will be able to do at the end

1. Explain what an LLM, an embedding, RAG and an AI agent are, in your own words.
2. Read every file in this repository and say what it does and why.
3. Draw LexAgent's architecture on a whiteboard from memory.
4. Run it locally with a free model and measure how good it is.
5. Add new features yourself, such as an MCP server, human approval, tracing and security checks. These are the "next step" projects in lesson 12.
6. Answer the common interview questions about agents, RAG and evaluation.

---

## How to use this course

Each lesson follows the same pattern:

| Section | What you do |
|---|---|
| 🎯 **Goal** | What you'll understand by the end |
| 🧠 **Concepts** | Plain-language explanation with analogies. No code yet. |
| 🔎 **In the code** | The exact file and lines in this repo, explained line by line |
| ▶️ **Run it** | A small script in `learn/exercises/` you run and watch |
| ✍️ **Your turn** | Small changes to try. This is where real learning happens. |
| 💬 **Interview corner** | Questions you'll be asked, with model answers (click to reveal) |
| ✅ **Checklist** | Tick these off before moving on |

**Rules that will make you successful:**

- **Type, don't copy-paste.** When a lesson shows code, retype it in a scratch file. Your fingers learn too.
- **Run everything.** Reading about a loop is not the same as watching it loop.
- **Break things on purpose.** Change a number, run it, see what fails, then change it back. `git checkout -- <file>` undoes any change.
- **Explain it out loud.** After each lesson, explain the main idea to an imaginary interviewer in 60 seconds. If you get stuck, re-read that part.
- **Keep a notes file.** Write down every term you didn't know. The [Glossary](../docs/GLOSSARY.md) explains most of them.

---

## Setup (do this once, about 15 minutes)

You need **Python 3.10 or newer** and **git**. Check with `python --version` (on some systems `python3 --version`).

```bash
# 1. Get the code (skip if you already have it)
git clone https://github.com/rangamramesh/LexAgent.git
cd LexAgent

# 2. Create a virtual environment: a private box for this project's packages
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
# Your prompt now starts with (.venv). Run the activate line again in every new terminal.

# 3. Install the project and its test tools
pip install -e ".[dev]"

# 4. Check that everything works
pytest -q
# You should see:  16 passed
```

**Lessons 01 to 10 run 100% offline.** You need no AI model, no API key and no internet after installing. All exercises use a pretend LLM so you can see every step.

**Lesson 11** shows you how to run LexAgent with a **real, free, local model** (Ollama). It takes about 5 GB of disk space.

> 💡 **Run exercises from the repository root** (the `LexAgent` folder), like this:
> `python learn/exercises/ex03_chunking.py`

---

## The course map

```mermaid
flowchart TD
    L1[01 Python toolkit] --> L2[02 LLMs & prompts]
    L2 --> L3[03 Chunking]
    L3 --> L4[04 Embeddings & vector search]
    L4 --> L5[05 Hybrid retrieval]
    L5 --> L6[06 Naive RAG]
    L6 --> L7[07 Agents & LangGraph]
    L7 --> L8[08 LexAgent graph, node by node]
    L8 --> L9[09 Testing agents]
    L9 --> L10[10 Evaluation]
    L10 --> L11[11 Running for real: CLI, API, UI, Docker]
    L11 --> L12[12 Next-step projects for your portfolio]
```

| # | Lesson | Big idea | Time | Exercise |
|---|---|---|---|---|
| 01 | [Python toolkit](01-python-toolkit.md) | The Python *beyond basics* this repo uses | 3–4 h | in-lesson |
| 02 | [LLMs and prompts](02-llms-and-prompts.md) | An LLM is a function: text in, text out | 2–3 h | `ex02_llm_basics.py` |
| 03 | [Chunking documents](03-chunking.md) | Cut long text into citable pieces | 2 h | `ex03_chunking.py` |
| 04 | [Embeddings and vector search](04-embeddings-and-vector-search.md) | Meaning as numbers | 2–3 h | `ex04_embeddings.py` |
| 05 | [Hybrid retrieval](05-hybrid-retrieval.md) | Meaning + keywords, fused | 3 h | `ex05_hybrid_search.py` |
| 06 | [Naive RAG](06-naive-rag.md) | Retrieve, then generate | 1–2 h | `ex06_naive_rag.py` |
| 07 | [Agents and LangGraph](07-agents-and-langgraph.md) | Loops, decisions, state | 3–4 h | `ex07_tiny_langgraph.py` |
| 08 | [The LexAgent graph, node by node](08-lexagent-graph-walkthrough.md) | The whole agent explained | 4 h | `ex08_run_lexagent_offline.py` |
| 09 | [Testing agents](09-testing-agents.md) | Fake LLMs make AI testable | 2 h | `pytest` |
| 10 | [Evaluation](10-evaluation.md) | Measure, don't guess | 3 h | `ex10_mini_eval.py` |
| 11 | [Running it for real](11-running-for-real.md) | Ollama, CLI, API, UI, Docker | 3 h | real commands |
| 12 | [Next-step projects](12-next-step-projects.md) | MCP, human-in-the-loop, tracing, security, deploy | 2–3 weeks | you build |

**Total for lessons 01–11: about 30–35 hours.** At 2–3 hours a day, that's about **2 weeks**. Lesson 12 is your **weeks 3–4** portfolio work, matching your 30-day plan.

### Suggested 2-week schedule

| Day | Do |
|---|---|
| 1 | Setup + Lesson 01 (part 1) |
| 2 | Lesson 01 (part 2) |
| 3 | Lesson 02 |
| 4 | Lesson 03 |
| 5 | Lesson 04 |
| 6 | Lesson 05 |
| 7 | Lesson 06 + review week 1 (explain lessons 02–06 out loud) |
| 8 | Lesson 07 |
| 9–10 | Lesson 08. This is the most important lesson, so take your time. |
| 11 | Lesson 09 |
| 12 | Lesson 10 |
| 13 | Lesson 11 |
| 14 | Review: draw the architecture from memory and answer every interview question |

---

## Your progress tracker

Copy this into your notes and tick as you go:

```
[ ] Setup done, pytest shows 16 passed
[ ] 01 Python toolkit
[ ] 02 LLMs and prompts
[ ] 03 Chunking
[ ] 04 Embeddings and vector search
[ ] 05 Hybrid retrieval
[ ] 06 Naive RAG
[ ] 07 Agents and LangGraph
[ ] 08 LexAgent graph walkthrough
[ ] 09 Testing agents
[ ] 10 Evaluation
[ ] 11 Running for real
[ ] 12 Project 1: real eval results in README
[ ] 12 Project 2: MCP server
[ ] 12 Project 3: human-in-the-loop + memory
[ ] 12 Project 4: tracing
[ ] 12 Project 5: security hardening
[ ] 12 Project 6: public deployment + demo video
```

## Other docs in this repo (use them alongside the course)

- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md): the reference description of the system. Read it after lesson 08.
- [docs/GLOSSARY.md](../docs/GLOSSARY.md): every term, linked to the code. Keep it open while you study.
- [docs/INTERVIEW_PREP.md](../docs/INTERVIEW_PREP.md): pitches and harder interview questions. Use it in week 2.

> ⚖️ LexAgent gives research support, not legal advice. The test fixtures in `tests/fixtures/` are **simplified, paraphrased** texts made for learning, not the official law.
