# Interview Prep: Talking About LexAgent

Use this to practise explaining the project. Read [ARCHITECTURE.md](ARCHITECTURE.md) for the details and [GLOSSARY.md](GLOSSARY.md) for the terms.

- [1. Pitches](#1-pitches)
- [2. Whiteboard version](#2-whiteboard-version)
- [3. Design decisions and trade-offs](#3-design-decisions-and-trade-offs)
- [4. Likely questions with answers](#4-likely-questions-with-answers)
- [5. Taking it to production](#5-taking-it-to-production)
- [6. Honest limitations](#6-honest-limitations)
- [7. Numbers to know](#7-numbers-to-know)
- [8. Practice checklist](#8-practice-checklist)

---

## 1. Pitches

### 30 seconds

> LexAgent answers compliance questions about the EU AI Act, GDPR and Digital Services Act with article-level citations. Instead of a single retrieve-and-answer step, it's a LangGraph agent: it plans sub-questions, runs hybrid search, grades its own evidence, rewrites queries when evidence is weak, and has a verifier reject unsupported claims. It runs fully locally on open models, and I benchmarked it against a naive RAG baseline on a 33-question golden set.

### 2 minutes (add these to the 30-second version)

1. **Problem.** Legal questions are multi-part and need exact citations. Naive RAG retrieves once and, if it misses, the model guesses.
2. **Data.** I chunk regulations by article, recital and annex rather than fixed token windows, so every passage maps to a precise citation.
3. **Retrieval.** Hybrid: vector search for meaning, BM25 for exact terms like "Annex III", fused with Reciprocal Rank Fusion, plus exact lookup when an article is named, then a cross-encoder reranker.
4. **Agent.** A state machine with two bounded self-correction loops: grade → rewrite → retrieve, and generate → verify → regenerate. If evidence never becomes sufficient, it says so instead of guessing.
5. **Proof.** An eval harness measures context recall, citation recall, faithfulness, out-of-scope refusal and latency for naive vs agentic. *(Quote your numbers here.)*
6. **Engineering.** Provider-agnostic LLM layer, FastAPI, Streamlit UI showing the agent's steps, Docker, and offline tests with a scripted LLM running in CI.

---

## 2. Whiteboard version

Practise drawing this in under two minutes:

```mermaid
flowchart LR
    Q([Q]) --> RT[Route/Plan]
    RT --> RE[Retrieve<br/>vector+BM25+RRF+rerank]
    RE --> GR{Grade}
    GR -- weak --> RW[Rewrite] --> RE
    GR -- ok --> GE[Generate + cite]
    GE --> VE{Verify}
    VE -- unsupported --> GE
    VE -- ok --> A([Answer])
```

Talk track: *"Two loops. The first fixes bad retrieval, the second fixes bad generation. Both are capped so cost and latency are bounded."*

---

## 3. Design decisions and trade-offs

| Decision | Why | Trade-off / alternative |
|---|---|---|
| **LangGraph state machine** instead of a free-form ReAct agent | Explicit, testable control flow; loops are bounded; every step is traced | Less flexible than letting the LLM choose any tool at any time |
| **Chunk by article** | Exact citations; chunks are semantically complete | Article sizes vary a lot, so long ones need sub-splitting |
| **Hybrid search + RRF** | Legal queries mix concepts and exact identifiers | Two indexes to maintain; RRF ignores score magnitudes |
| **Exact article lookup** | If the user names "Art. 22", it must be in context | Regex-based; won't catch every phrasing |
| **Cross-encoder reranker on a shortlist** | More accurate relevance than vectors alone | Extra latency; so it only runs on ~15–18 candidates |
| **Grade all passages in one LLM call** | One call instead of one per passage | Long prompt; a small model may misjudge in a long list |
| **Separate verifier** | Catches unsupported claims the writer missed | Extra LLM call; an LLM checking an LLM isn't perfect |
| **Small model for control, larger for writing** | Routing/grading are simple; saves time and cost | Two models to configure |
| **Local models by default** | Free, private, reproducible | Smaller models are weaker than frontier APIs |
| **Retrieval metrics based on expected articles** | Cheap, deterministic, easy to explain | Doesn't measure answer completeness; judge metric covers part of that |
| **Scripted `FakeLLM` in tests** | Tests the graph logic offline, fast and deterministic | Doesn't test model quality; that's what evals are for |

---

## 4. Likely questions with answers

### Fundamentals

**Q: What's the difference between RAG and agentic RAG?**
RAG is a fixed pipeline: retrieve, then generate. Agentic RAG lets the system decide what to do next based on intermediate results. In LexAgent the agent decides whether a question is in scope, how to split it, whether the evidence is good enough, whether to search again with different wording, and whether the answer is supported.

**Q: Why not just fine-tune a model on the regulations?**
Fine-tuning teaches style and patterns, not reliable recall of exact text. It can't cite, it's expensive to update when guidance changes, and it still hallucinates. RAG keeps the source of truth outside the model, updatable and citable.

**Q: Why not put the whole regulation in the context window?**
The three regulations together are very long, so it would be slow and expensive per question, and models attend less reliably to details buried in very long contexts. Retrieval focuses the model on the few passages that matter and makes citations precise.

### Retrieval

**Q: Why hybrid search?**
Dense vectors match meaning ("hiring tools" ↔ "recruitment of natural persons") but are weak on exact identifiers. BM25 is the opposite. Legal questions need both.

**Q: Explain Reciprocal Rank Fusion.**
Each document's score is the sum over result lists of 1 / (60 + rank). It only uses positions, so it can combine a cosine-similarity list and a BM25 list whose scores aren't comparable. Documents ranked well by both rise to the top.

**Q: Bi-encoder vs cross-encoder?**
A bi-encoder embeds query and document separately, so you can precompute document vectors and search millions quickly. A cross-encoder reads both together and is more accurate but has to run per pair at query time. So: bi-encoder for recall over the corpus, cross-encoder to rerank a shortlist.

**Q: How did you choose the chunking strategy?**
The documents have a strong natural structure, and the output requires article citations. Chunking by article means each chunk is complete and has its citation built in. I embed the citation and article title along with the text to strengthen short-query matching.

**Q: How do you handle a question that spans regulations?**
The router returns several regulations and sub-questions; each sub-question is retrieved separately, results are deduplicated, and the grader judges them together. The mixed CV-screening question in the golden set tests exactly this.

### Agent design

**Q: How do you stop the agent from looping forever?**
Three layers: retrieval attempts are capped at 3, generation attempts at 2, and LangGraph has a recursion limit of 40 steps. When the caps are hit without enough evidence, the agent answers with what it has or says it couldn't find support.

**Q: What happens if the LLM returns invalid JSON?**
`parse_json` strips code fences, extracts the first JSON object from surrounding text, and falls back to a safe default (e.g. route = regulatory, sufficient = false). The agent degrades rather than crashes. Ollama's JSON mode also makes invalid output rare.

**Q: Why a separate verifier instead of asking the generator to be careful?**
Self-checking within one generation is weak, because the model is committed to what it wrote. A separate call with a narrow job ("is each claim supported by these sources?") is more reliable, and its result is machine-readable, so the graph can act on it.

**Q: Why LangGraph rather than plain Python?**
For a pipeline this size, plain Python would work. LangGraph gives explicit state, conditional edges, loop safety, and a structure that maps directly to the diagram, so it's easier to reason about, extend (e.g. human approval steps) and explain.

### Evaluation

**Q: How do you know it works?**
A 33-question golden set covering the three regulations, a multi-regulation question and out-of-scope questions. I measure whether the expected articles were retrieved (context recall), whether they were cited (citation recall), optional LLM-judged faithfulness, refusal accuracy and latency, for both naive and agentic. Offline tests separately check every branch of the graph.

**Q: What are the weaknesses of LLM-as-judge?**
The judge can be lenient, biased toward fluent answers, or share the generator's blind spots, especially if it's the same model. I'd validate it by hand-labelling a sample and checking agreement, and use a different or stronger model as judge.

**Q: What did the agentic version improve, and what did it cost?**
*(Answer from your results.)* Typically: higher recall and citation accuracy on multi-part and vaguely worded questions, correct refusals, at the cost of more LLM calls and higher latency. Be ready to say which questions improved and which didn't.

### Engineering

**Q: How is the code tested without a GPU or model?**
`FakeLLM` returns scripted responses based on which prompt it receives, and `HashEmbedder` creates vectors without downloading a model. Tests cover the happy path, the rewrite loop, verifier-triggered regeneration, out-of-scope routing and honest give-up. They run in under a second in CI.

**Q: How would you switch to a different LLM?**
Change `LLM_PROVIDER` and `LLM_MODEL` in `.env`. All model access goes through one `chat()` interface in `llm.py`; adding a provider is one small class.

---

## 5. Taking it to production

Good answers to "How would you scale or productionise this?":

- **Serving:** run the API behind a load balancer; move Qdrant to server mode; cache embeddings and frequent answers.
- **Latency:** stream the final answer; run sub-question retrievals in parallel; use a small model for control steps; skip the verifier for simple lookups.
- **Freshness:** scheduled re-ingestion when EUR-Lex publishes amendments; store document versions and effective dates as metadata.
- **Observability:** send traces to Langfuse or LangSmith; track cost, latency and refusal rate per step; alert on spikes.
- **Quality:** run the eval suite in CI and block merges that lower metrics; collect user feedback as new golden questions.
- **Security:** treat retrieved and web content as data, not instructions (prompt-injection defence); rate-limit the API; no personal data in logs.
- **Multi-tenancy:** let companies upload internal policies, filtered by tenant ID in the vector store.

---

## 6. Honest limitations

Interviewers respect candidates who know the weak spots:

- The verifier is itself an LLM, so it can miss errors or flag correct claims.
- Small local models sometimes misgrade relevance in long passage lists.
- The default embedding model is English-only; German questions need a multilingual model such as `bge-m3`.
- Chunking relies on EUR-Lex formatting; a layout change could break parsing (there's a test for the current format).
- The golden set is small and the expected citations were written by one person.
- Only the base regulations are indexed, not amendments, delegated acts or official guidance.

---

## 7. Numbers to know

| Thing | Value |
|---|---|
| Regulations indexed | 3 (AI Act, GDPR, DSA) |
| Max chunk size | 1,800 characters |
| Embedding model / dimensions | bge-small-en-v1.5 / 384 |
| Candidates per retriever | 20 vector + 20 BM25 |
| RRF constant | k = 60 |
| Passages kept per query | 6 |
| Max retrieval attempts | 3 |
| Max generation attempts | 2 |
| Graph recursion limit | 40 |
| LLM calls, best case | 4 (route, grade, generate, verify) |
| Golden set | 33 questions |
| Tests | 16, offline, under 1 second |
| Your eval results | *fill in after running `python evals/run_eval.py`* |

---

## 8. Practice checklist

- [ ] Say the 30-second pitch without notes
- [ ] Draw the whiteboard diagram in under 2 minutes
- [ ] Explain RRF and bi- vs cross-encoder with a simple example
- [ ] Run `lexagent ask "…" --trace` and narrate each step out loud
- [ ] Run the evals and know your numbers and one failure case
- [ ] Explain one thing you'd change, and why
- [ ] Walk through `graph.py` from top to bottom in 5 minutes
