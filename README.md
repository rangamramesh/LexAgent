# ⚖️ LexAgent

**Self-correcting agentic RAG for EU AI Act, GDPR & DSA compliance questions, with article-level citations.**

Ask *"We're building a CV-screening tool. What do the AI Act and GDPR require?"* and LexAgent plans sub-questions, searches the official EUR-Lex texts, grades its own evidence, re-queries when evidence is thin, drafts a cited answer, and has a verifier reject unsupported claims before you see them.

## Ways to run

| | **Fully local** (default) | **Google Cloud Run + Gemini** | **AWS Lambda + Bedrock** |
|---|---|---|---|
| LLM | Ollama on your machine (e.g. `qwen2.5:7b`) | Gemini API (e.g. `gemini-3.5-flash-lite`) | Amazon Bedrock (e.g. Gemma 3 12B) |
| Search index, embeddings, reranker | Local | Inside the container | Inside the container |
| Your questions leave the machine? | **No** | Sent to Gemini (free tier may use them to improve Google products) | Sent to Bedrock, not stored |
| Cost | Free | Free tiers | Lambda free tier + about $0.003 per question |
| Setup | [Quickstart](#quickstart) | [Deploy to Cloud Run](docs/DEPLOY_GCP.md) | [Deploy to Cloud Run](docs/DEPLOY_GCP.md) | Cloud Run + Gemini: one script in Cloud Shell, cost, privacy, troubleshooting |
| [Deploy to AWS](docs/DEPLOY_AWS.md) |

Same code, same agent, same chat page: only `LLM_PROVIDER` changes. The page shows which mode is running.

---|---|---|
| LLM | Ollama on your machine (e.g. `qwen2.5:7b`) | Amazon Bedrock (e.g. Gemma 3 12B) |
| Search index, embeddings, reranker | Local | Local, inside the Lambda image |
| Your questions leave the machine? | **No** | Sent to Bedrock, not stored |
| Cost | Free | Lambda free tier + about $0.003 per question |
| Setup | [Quickstart](#quickstart) | [Deploy to AWS](docs/DEPLOY_AWS.md) |

Same code, same agent, same chat page: only `LLM_PROVIDER` changes. The page shows which mode is running.

---

## Why "agentic"?

A naive RAG pipeline retrieves once and hopes. LexAgent is a [LangGraph](https://github.com/langchain-ai/langgraph) state machine that makes decisions:

```mermaid
flowchart LR
    Q([Question]) --> R[Route & plan<br/>sub-questions]
    R -- out of scope --> F
    R --> RET[Hybrid retrieve<br/>vector + BM25 + article lookup]
    RET --> G{Grade<br/>evidence}
    G -- insufficient --> RW[Rewrite queries] --> RET
    G -- still insufficient --> WEB[Web search<br/>optional] --> GEN
    G -- sufficient --> GEN[Generate<br/>cited answer]
    GEN --> V{Verify<br/>claims}
    V -- unsupported --> GEN
    V -- supported --> F([Answer + sources])
```

| Node | What it does |
|---|---|
| **Route & plan** | Rejects out-of-scope questions, picks relevant regulations, decomposes multi-part questions |
| **Hybrid retrieve** | Dense vectors (Qdrant) + BM25, fused with Reciprocal Rank Fusion; exact lookup when an article is named; metadata filter by regulation; cross-encoder rerank |
| **Grade** | LLM judges which passages are relevant and whether they are sufficient (Corrective RAG) |
| **Rewrite** | Reformulates queries in the vocabulary of the legal text, capped retries |
| **Generate** | Answers only from sources, every claim cited `[n]` |
| **Verify** | Checks each claim against sources; unsupported claims trigger regeneration, then are flagged |

### Design decisions

- **Structure-aware chunking.** Regulations are chunked by *article, recital and annex*, never fixed token windows, so every chunk maps to a precise citation like `GDPR, Art. 22`.
- **Hybrid search.** Legal questions mix semantics ("hiring tools") with exact terms ("Annex III", "Art. 22"). BM25 catches the terms, embeddings catch the meaning.
- **Honest failure.** If evidence never becomes sufficient, LexAgent says so instead of guessing.
- **Small model for control, big model for writing.** Routing, grading and verification can use a faster model (`LLM_FAST_MODEL`).

---

## Quickstart

```bash
# 1. Install a local LLM (free): https://ollama.com
ollama pull qwen2.5:7b

# 2. Install LexAgent
git clone https://github.com/rangamramesh/LexAgent.git && cd LexAgent
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[ui,dev]"
cp .env.example .env

# 3. Download & index the AI Act, GDPR and DSA from EUR-Lex (a few minutes on first run)
lexagent ingest

# 4. Ask
lexagent ask "Is a CV-screening tool high-risk under the AI Act?" --trace
```

**Chat page:** `lexagent serve`, then open http://127.0.0.1:8000. It streams each agent step live, the same page as the AWS demo.
**REST API:** http://127.0.0.1:8000/docs (`POST /ask`, `POST /ask/stream`)
**Streamlit UI (alternative):** `streamlit run app/streamlit_app.py`

**Use a cloud model from your laptop instead of Ollama:**

```bash
LLM_PROVIDER=gemini GEMINI_API_KEY=... LLM_MODEL=gemini-3.5-flash-lite lexagent serve
```

or Bedrock (needs an AWS profile with Bedrock access):

```bash
LLM_PROVIDER=bedrock BEDROCK_REGION=eu-west-1 LLM_MODEL=google.gemma-3-12b-it lexagent serve
```

> 💡 If `ingest` reports that EUR-Lex returned an unexpected page, open the URL it prints in your browser, save the page as `data/raw/<id>.html` (e.g. `data/raw/gdpr.html`) and run `lexagent ingest` again.

> 💡 Low on RAM? Use `qwen2.5:3b` or `llama3.2:3b` as `LLM_FAST_MODEL`. Have API credits? Set `LLM_PROVIDER=anthropic`.

---

## Evaluation

`evals/golden.jsonl` holds 33 questions with expected article citations (AI Act, GDPR, DSA, multi-regulation and out-of-scope). Compare naive RAG and agentic RAG:

```bash
python evals/run_eval.py            # add --judge for LLM-as-judge faithfulness
```

It reports, for each system, **context recall** (expected articles retrieved), **citation recall** (expected
articles cited), **faithfulness** (optional LLM judge), **scope accuracy** (correct refusal of out-of-scope
questions) and **latency**, and writes a ready-to-paste table to `evals/results/`.

---

## Documentation

| Guide | What's inside |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Project structure, ingestion and agent flow diagrams, hybrid retrieval, state, a request step by step, configuration |
| [Glossary](docs/GLOSSARY.md) | RAG, agentic, retrieval, LangGraph, evaluation and EU regulation terms, each linked to the code |
| [Design notes](docs/DESIGN_NOTES.md) | Design decisions and trade-offs, design FAQ, production roadmap, known limitations and key parameters |
| [Deploy to AWS](docs/DEPLOY_AWS.md) | Lambda + Bedrock architecture, cost, one-time setup, deploy and troubleshooting |

---

## Project structure

```
lexagent/
├── ingest/        # EUR-Lex download + article-aware chunker
├── retrieval/     # embeddings, hybrid retriever (Qdrant + BM25 + RRF + rerank)
├── agent/         # LangGraph nodes, prompts, state, tools
├── llm.py         # Ollama / Gemini / Bedrock / Anthropic / fake providers
├── naive.py       # baseline for evals
├── api.py         # FastAPI
└── cli.py         # `lexagent ingest | ask | serve`
app/               # Streamlit UI
evals/             # golden set + benchmark script
tests/             # offline tests with a scripted LLM (no model needed)
```

## Tests

```bash
pytest -q
```

Tests run offline with a scripted LLM and a hashing embedder. They cover the happy path, the corrective rewrite loop, verifier-triggered regeneration, out-of-scope routing and honest give-up.

## Roadmap

- [ ] Publish benchmark results (naive vs agentic)
- [ ] Multilingual retrieval (`bge-m3`) so German questions work
- [ ] Ragas metrics + Langfuse tracing
- [ ] Compliance checklist export (Markdown/PDF)
- [ ] Add more regulations (Data Act, NIS2, Cyber Resilience Act)
- [ ] Docker deploy with a public demo

## Disclaimer

LexAgent is a research and portfolio project. It provides research support, **not legal advice**. Always check the official text on [EUR-Lex](https://eur-lex.europa.eu).

## License

MIT
