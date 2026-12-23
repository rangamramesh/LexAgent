# Design Notes

Why LexAgent is built the way it is, common questions about the design, and what would change for production. See [ARCHITECTURE.md](ARCHITECTURE.md) for the structure and [GLOSSARY.md](GLOSSARY.md) for the terms.

- [Design decisions and trade-offs](#design-decisions-and-trade-offs)
- [Design FAQ](#design-faq)
- [Production roadmap](#production-roadmap)
- [Known limitations](#known-limitations)
- [Key parameters](#key-parameters)

---

## Design decisions and trade-offs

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

## Design FAQ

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

### Engineering

**Q: How is the code tested without a GPU or model?**
`FakeLLM` returns scripted responses based on which prompt it receives, and `HashEmbedder` creates vectors without downloading a model. Tests cover the happy path, the rewrite loop, verifier-triggered regeneration, out-of-scope routing and honest give-up. They run in under a second in CI.

**Q: How would you switch to a different LLM?**
Change `LLM_PROVIDER` and `LLM_MODEL` in `.env`. All model access goes through one `chat()` interface in `llm.py`; adding a provider is one small class.

---

## Production roadmap

How this would change to run as a production service:

- **Serving:** run the API behind a load balancer; move Qdrant to server mode; cache embeddings and frequent answers.
- **Latency:** stream the final answer; run sub-question retrievals in parallel; use a small model for control steps; skip the verifier for simple lookups.
- **Freshness:** scheduled re-ingestion when EUR-Lex publishes amendments; store document versions and effective dates as metadata.
- **Observability:** send traces to Langfuse or LangSmith; track cost, latency and refusal rate per step; alert on spikes.
- **Quality:** run the eval suite in CI and block merges that lower metrics; collect user feedback as new golden questions.
- **Security:** treat retrieved and web content as data, not instructions (prompt-injection defence); rate-limit the API; no personal data in logs.
- **Multi-tenancy:** let companies upload internal policies, filtered by tenant ID in the vector store.

---

## Known limitations

- The verifier is itself an LLM, so it can miss errors or flag correct claims.
- Small local models sometimes misgrade relevance in long passage lists.
- The default embedding model is English-only; German questions need a multilingual model such as `bge-m3`.
- Chunking relies on EUR-Lex formatting; a layout change could break parsing (there's a test for the current format).
- The golden set is small and the expected citations were written by one person.
- Only the base regulations are indexed, not amendments, delegated acts or official guidance.

---

## Key parameters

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
