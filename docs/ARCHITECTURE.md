# LexAgent Architecture

This document explains how LexAgent is built: the folders, the two main flows (ingestion and question answering), and what each part of the code does. Diagrams are written in Mermaid and render directly on GitHub.

- [1. Big picture](#1-big-picture)
- [2. Project structure](#2-project-structure)
- [3. Ingestion flow](#3-ingestion-flow)
- [4. Question-answering flow (the agent)](#4-question-answering-flow-the-agent)
- [5. Hybrid retrieval in detail](#5-hybrid-retrieval-in-detail)
- [6. Agent state](#6-agent-state)
- [7. One request, step by step](#7-one-request-step-by-step)
- [8. Evaluation flow](#8-evaluation-flow)
- [9. Configuration reference](#9-configuration-reference)

---

## 1. Big picture

LexAgent has two phases:

1. **Offline ingestion** (run once): download the regulations, split them into citable chunks, and index them.
2. **Online question answering** (every request): an agent plans, retrieves, checks its evidence, answers with citations, and verifies the answer.

```mermaid
flowchart LR
    subgraph Offline["Offline: lexagent ingest"]
        E[EUR-Lex HTML] --> T[Plain text] --> C[Article-aware chunks]
        C --> V[(Qdrant vectors)]
        C --> J[(chunks.jsonl)]
    end
    subgraph Online["Online: lexagent ask / API / UI"]
        Q([User question]) --> A[LangGraph agent]
        A <--> R[Hybrid retriever]
        A <--> L[LLM via Ollama]
        A --> O([Cited answer + trace])
    end
    V --> R
    J --> R
```

---

## 2. Project structure

```
LexAgent/
├── lexagent/                  # the Python package
│   ├── config.py              # all settings (env vars / .env), one place
│   ├── llm.py                 # LLM providers: Ollama, Anthropic, FakeLLM; JSON parsing helper
│   ├── ingest/
│   │   ├── sources.py         # which regulations exist (id, name, CELEX number, URL)
│   │   ├── download.py        # fetch EUR-Lex HTML → clean text (or use a manually saved page)
│   │   └── chunker.py         # split text into articles / recitals / annexes → Chunk objects
│   ├── retrieval/
│   │   ├── embeddings.py      # FastEmbedder (local ONNX models) and HashEmbedder (tests)
│   │   └── hybrid.py          # HybridRetriever: Qdrant + BM25 + RRF + article lookup + rerank
│   ├── agent/
│   │   ├── state.py           # AgentState: the data passed between graph nodes
│   │   ├── prompts.py         # every prompt (router, grader, rewriter, answer, verifier)
│   │   ├── graph.py           # LexAgent class: nodes, routing functions, graph wiring
│   │   └── tools.py           # optional web search (DuckDuckGo)
│   ├── naive.py               # baseline "retrieve once, answer once" pipeline for comparison
│   ├── api.py                 # FastAPI: POST /ask, GET /health
│   └── cli.py                 # `lexagent ingest | ask | serve`
├── app/streamlit_app.py       # chat UI that shows the agent's steps
├── evals/
│   ├── golden.jsonl           # 33 questions with the articles a good answer must cite
│   └── run_eval.py            # naive vs agentic benchmark → JSON + Markdown table
├── tests/                     # offline tests with a scripted LLM and small fixture texts
├── docs/                      # architecture, glossary, interview prep (you are here)
├── .github/workflows/tests.yml# CI: runs pytest on every push
├── Dockerfile, docker-compose.yml, Makefile, pyproject.toml, .env.example
└── data/                      # created by `ingest` (git-ignored): raw text, chunks, Qdrant index
```

### What each module is responsible for

| Module | Responsibility | Key idea to mention in an interview |
|---|---|---|
| `config.py` | Typed settings via `pydantic-settings` | One source of truth; swap models without code changes |
| `llm.py` | Uniform `chat(system, user, json_mode, fast)` | Provider-agnostic; `fast=True` routes control tasks to a smaller model |
| `chunker.py` | Structure-aware chunking | Chunks follow legal structure, so citations are exact |
| `embeddings.py` | Text → vectors | Local ONNX models: free, private, no GPU needed |
| `hybrid.py` | Find the best passages | Dense + sparse search fused with RRF, then reranked |
| `graph.py` | Decide what to do next | A state machine with loops for self-correction |
| `naive.py` | Baseline | Lets you prove the agent adds value with numbers |
| `run_eval.py` | Measurement | Retrieval and citation metrics on a golden set |

---

## 3. Ingestion flow

```mermaid
flowchart TD
    S[sources.py<br/>AI Act, GDPR, DSA] --> D{data/raw/id.html<br/>saved manually?}
    D -- yes --> H[Read local HTML]
    D -- no --> F[Download from EUR-Lex]
    H --> X[html_to_text<br/>strip tags, glue list markers]
    F --> X
    X --> K[chunk_regulation]
    K --> K1[Recitals<br/>between 'Whereas:' and 'HAVE ADOPTED']
    K --> K2[Articles<br/>'Article N' + title line]
    K --> K3[Annexes<br/>'ANNEX III' ...]
    K1 & K2 & K3 --> SP[Split long articles<br/>on paragraph boundaries, max 1800 chars]
    SP --> CH[Chunk objects<br/>id, regulation, kind, ref, title, chapter, text]
    CH --> SAVE[(chunks.jsonl)]
    CH --> EMB[Embed citation + title + text]
    EMB --> QD[(Qdrant collection<br/>payload: regulation, kind, ref)]
```

**Why this design**

- **Chunk by legal unit, not by token count.** A fixed 512-token window can cut Article 6 in half and mix it with Article 7. Then the model can't cite precisely. Here each chunk is one article (or part of a long one), so the citation `AI Act, Art. 6` is always correct.
- **Embed the citation and title with the text.** "Article 22: Automated individual decision-making" gives the vector a strong anchor, so short queries still match.
- **Stable IDs.** Each chunk ID is a UUID derived from `regulation|kind|ref|part`. Re-ingesting produces the same IDs, which keeps evaluation results comparable.

---

## 4. Question-answering flow (the agent)

```mermaid
flowchart TD
    START([Question]) --> ROUTE[route<br/>classify + pick regulations + sub-questions]
    ROUTE -- out_of_scope --> FIN
    ROUTE -- regulatory --> RET[retrieve<br/>hybrid search per sub-question]
    RET --> GRADE[grade<br/>which passages are relevant? enough?]
    GRADE -- sufficient --> GEN[generate<br/>answer only from sources, cite n]
    GRADE -- "not enough, attempts < 3" --> RW[rewrite<br/>new queries in legal vocabulary]
    RW --> RET
    GRADE -- "still not enough, web enabled" --> WEB[web_search] --> GEN
    GRADE -- "still not enough, some evidence" --> GEN
    GRADE -- "no evidence at all" --> FIN
    GEN --> VER[verify<br/>is every claim supported?]
    VER -- "unsupported, attempts < 2" --> GEN
    VER -- supported --> FIN[finalize<br/>keep cited sources, add warnings + disclaimer]
    FIN --> END([Answer + sources + trace])
```

### The nodes

| Node | LLM call? | Input | Output |
|---|---|---|---|
| `route` | yes (fast model, JSON) | question | `route`, `regulations`, `queries` (sub-questions) |
| `retrieve` | no | queries, regulation filter | `docs` (new candidate passages, deduplicated), `attempts += 1` |
| `grade` | yes (fast model, JSON) | question + numbered passages | `relevant` (accumulated), `sufficient`, `missing` |
| `rewrite` | yes (fast model, JSON) | question, tried queries, what's missing | new `queries`, widened `regulations` |
| `web_search` | no | question | extra `relevant` sources of kind `web` |
| `generate` | yes (main model) | question + relevant sources (+ verifier feedback) | `answer` with `[n]` citations |
| `verify` | yes (fast model, JSON) | sources + draft answer | `verified`, `unsupported`, `feedback` |
| `finalize` | no | everything | final `answer`, `sources` actually cited |

### The routing functions (edges)

| After | Rule |
|---|---|
| `route` | `regulatory` → `retrieve`; otherwise → `finalize` (polite refusal) |
| `grade` | sufficient → `generate`; else if attempts < `MAX_RETRIEVAL_ATTEMPTS` → `rewrite`; else if web search enabled and unused → `web_search`; else if any evidence → `generate`; else → `finalize` ("I won't guess") |
| `verify` | verified or attempts ≥ `MAX_GENERATION_ATTEMPTS` → `finalize`; else → `generate` with feedback |

The loops are bounded twice: by the attempt counters, and by LangGraph's `recursion_limit=40`. So the agent can never loop forever.

---

## 5. Hybrid retrieval in detail

```mermaid
flowchart LR
    Q[query] --> VE[embed query]
    VE --> VS[Qdrant search<br/>top 20, filtered by regulation]
    Q --> TK[tokenize, drop stopwords]
    TK --> BM[BM25 scores<br/>top 20, filtered]
    Q --> LK[regex: 'Art. 22', 'Article 6'<br/>exact lookup]
    VS --> RRF[Reciprocal Rank Fusion<br/>score = Σ 1 / 60 + rank]
    BM --> RRF
    LK --> BOOST[+1.0 boost]
    BOOST --> RRF
    RRF --> CAND[top max 3k, 15 candidates]
    CAND --> RR{reranker<br/>enabled?}
    RR -- yes --> CE[cross-encoder scores<br/>query × passage, lookup hits +10]
    RR -- no --> TOP
    CE --> TOP[top k = 6]
```

- **Dense search** catches meaning: "hiring bots" ≈ "recruitment or selection of natural persons".
- **BM25** catches exact terms: "Annex III", "DPIA", "Art. 22".
- **RRF** combines the two ranked lists without having to normalise their very different score scales.
- **Exact article lookup** guarantees that when the user names an article, it is in the context.
- **Cross-encoder reranking** reads query and passage *together*, which is more accurate than comparing two separate vectors. It's too slow for the whole corpus, so it only runs on the shortlist.

---

## 6. Agent state

LangGraph passes one `AgentState` dictionary between nodes. Each node returns only the keys it changes; LangGraph merges them in. `trace` uses an *add* reducer, so each node appends its step instead of overwriting the list.

```mermaid
stateDiagram-v2
    [*] --> Routed: question
    Routed --> Retrieved: queries, regulations
    Retrieved --> Graded: docs, attempts
    Graded --> Retrieved: rewrite → new queries
    Graded --> Drafted: relevant, sufficient
    Drafted --> Verified: answer, gen_attempts
    Verified --> Drafted: feedback
    Verified --> Final: verified
    Routed --> Final: out_of_scope
    Graded --> Final: no evidence
    Final --> [*]: answer, sources, trace
```

| Key | Set by | Meaning |
|---|---|---|
| `question` | caller | the user's question |
| `route`, `regulations`, `queries` | route / rewrite | plan and filters |
| `docs` | retrieve | candidates from the latest retrieval only |
| `relevant` | grade / web_search | evidence accumulated across all attempts |
| `sufficient`, `missing` | grade | is the evidence enough, and if not, what's missing |
| `attempts`, `gen_attempts` | retrieve / generate | loop counters |
| `answer`, `verified`, `unsupported`, `feedback` | generate / verify | draft and its check |
| `sources` | finalize | only the sources the final answer cites |
| `trace` | every node | step name, duration in ms, and details |

---

## 7. One request, step by step

```mermaid
sequenceDiagram
    actor U as User
    participant API as API / CLI / UI
    participant G as Agent graph
    participant LLM as LLM (Ollama)
    participant R as HybridRetriever
    U->>API: "We screen CVs with AI. What do AI Act and GDPR require?"
    API->>G: invoke({question})
    G->>LLM: ROUTER prompt
    LLM-->>G: regulatory, [ai_act, gdpr], 2 sub-questions
    loop each sub-question
        G->>R: search(query, regulations)
        R-->>G: passages
    end
    G->>LLM: GRADER prompt + passages
    LLM-->>G: relevant [2,5], sufficient=false
    G->>LLM: REWRITER prompt
    LLM-->>G: ["Annex III employment recruitment"]
    G->>R: search(new query)
    R-->>G: Annex III, Art. 6
    G->>LLM: GRADER prompt
    LLM-->>G: sufficient=true
    G->>LLM: ANSWER prompt + sources
    LLM-->>G: draft with [1][2][3]
    G->>LLM: VERIFIER prompt
    LLM-->>G: supported=true
    G-->>API: answer, sources, trace
    API-->>U: cited answer + steps
```

---

## 8. Evaluation flow

```mermaid
flowchart LR
    GS[(golden.jsonl<br/>question + expected articles)] --> N[naive RAG]
    GS --> A[agentic graph]
    N --> M[metrics]
    A --> M
    M --> CR[context_recall<br/>expected ∈ retrieved?]
    M --> CI[citation_recall<br/>expected ∈ cited?]
    M --> FA[faithfulness<br/>LLM judge, --judge]
    M --> SC[scope_accuracy<br/>refuses off-topic?]
    M --> LT[latency_s]
    CR & CI & FA & SC & LT --> OUT[evals/results/*.json + *.md]
```

The golden set stores **which articles a correct answer must rely on**, not a reference answer text. That makes the metrics cheap, deterministic and easy to explain, and avoids needing an LLM to compare free text for the retrieval metrics.

---

## 9. Configuration reference

All settings live in `lexagent/config.py` and can be overridden in `.env`.

| Setting | Default | What it controls |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama`, `anthropic` or `fake` |
| `LLM_MODEL` | `qwen2.5:7b` | model for writing answers |
| `LLM_FAST_MODEL` | (= `LLM_MODEL`) | model for route / grade / rewrite / verify |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | dense embedding model (384 dimensions) |
| `RERANKER_MODEL` | `Xenova/ms-marco-MiniLM-L-6-v2` | cross-encoder reranker |
| `TOP_K_VECTOR` / `TOP_K_BM25` | 20 / 20 | candidates from each retriever |
| `TOP_K_FINAL` | 6 | passages per query after fusion and rerank |
| `MAX_RETRIEVAL_ATTEMPTS` | 3 | corrective-RAG loop cap |
| `MAX_GENERATION_ATTEMPTS` | 2 | verify → regenerate cap |
| `WEB_SEARCH_ENABLED` | `false` | fall back to DuckDuckGo when the corpus isn't enough |
