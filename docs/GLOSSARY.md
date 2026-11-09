# Glossary

Terms used in LexAgent, grouped by topic. Each entry says what the term means and **where it shows up in this repo**, so you can connect the theory to the code.

- [RAG fundamentals](#rag-fundamentals)
- [Agentic patterns](#agentic-patterns)
- [Retrieval and search](#retrieval-and-search)
- [Models and inference](#models-and-inference)
- [LangGraph](#langgraph)
- [Evaluation](#evaluation)
- [Safety and reliability](#safety-and-reliability)
- [EU regulation terms](#eu-regulation-terms)

---

## RAG fundamentals

**LLM (Large Language Model)**
A model trained to predict text. It's good at language but has no reliable memory of exact legal wording, and it doesn't know anything after its training cutoff.
→ `lexagent/llm.py`

**RAG (Retrieval-Augmented Generation)**
Give the LLM relevant documents at question time and tell it to answer only from them. This grounds answers in a source you control and lets you cite it.
→ the whole project; the simplest version is `lexagent/naive.py`

**Naive RAG**
Retrieve once, generate once, no checks. Fast and simple, but if retrieval misses, the answer is wrong or invented.
→ `lexagent/naive.py`, used as the baseline in evals

**Corpus**
The full set of documents the system can search. Here: the AI Act, GDPR and DSA.
→ `lexagent/ingest/sources.py`

**Chunk / chunking**
Splitting documents into smaller pieces for indexing. Pieces must be small enough to be precise and big enough to be meaningful.
→ `lexagent/ingest/chunker.py`

**Structure-aware chunking**
Chunking along the document's own structure (articles, sections) instead of fixed token windows.
→ chunks are articles, recitals and annexes; long articles are split on paragraph boundaries at 1,800 characters

**Context window**
The maximum text an LLM can read in one call. Retrieval exists partly because the whole corpus doesn't fit.

**Grounding**
Tying each statement in the answer to a source passage.
→ the `ANSWER` prompt requires `[n]` citations; `finalize` keeps only cited sources

**Citation**
A pointer from a claim to its source, e.g. `GDPR, Art. 22`.
→ `Chunk.citation` in `chunker.py`

---

## Agentic patterns

**Agent**
An LLM-driven system that decides its own next step (search again, answer, refuse) instead of following one fixed path.
→ `lexagent/agent/graph.py`

**Agentic RAG**
RAG where an agent controls retrieval: it plans queries, judges results, and retries or changes strategy.

**Router**
A step that classifies the request and picks a path, e.g. out of scope vs regulatory, and which regulations to search.
→ `route` node, `ROUTER` prompt

**Query decomposition / planning**
Splitting a complex question into simpler sub-questions that are retrieved separately.
→ `sub_questions` returned by the router

**Query rewriting**
Reformulating a query that didn't work, often into the vocabulary of the source documents ("hiring bots" → "recruitment or selection of natural persons").
→ `rewrite` node, `REWRITER` prompt

**Corrective RAG (CRAG)**
A pattern where retrieved documents are graded, and weak retrieval triggers corrective actions such as rewriting the query or searching the web.
→ `grade` → `rewrite` → `retrieve` loop, optional `web_search`

**Self-RAG / self-reflection**
The model critiques its own output and revises it. LexAgent's version is a separate verifier step.
→ `verify` → `generate` loop

**Grader**
An LLM step that judges whether passages are relevant and whether together they're sufficient.
→ `grade` node, `GRADER` prompt

**Verifier**
An LLM step that checks each claim in the draft against the sources.
→ `verify` node, `VERIFIER` prompt

**Tool / tool use**
A function the agent can call to act outside the model, e.g. search.
→ hybrid search; `agent/tools.py` web search

**Trace**
The recorded list of steps an agent took, with timings. Essential for debugging and for showing how the agent reasons.
→ `trace` in the state; printed by `lexagent ask --trace`; shown in the Streamlit UI

**Human-in-the-loop**
A person reviews or approves steps. Not implemented yet; a natural extension for high-stakes answers.

---

## Retrieval and search

**Embedding**
A list of numbers (vector) that represents the meaning of a text. Similar meanings → nearby vectors.
→ `retrieval/embeddings.py`; default model `BAAI/bge-small-en-v1.5` (384 dimensions)

**Dense retrieval / vector search / semantic search**
Find chunks whose embeddings are closest to the query's embedding. Good at meaning and paraphrase, weaker at exact terms and numbers.
→ `HybridRetriever._vector`

**Cosine similarity**
Similarity of two vectors measured by the angle between them (1 = same direction).
→ Qdrant collection uses `Distance.COSINE`

**Vector database**
Stores vectors and finds nearest neighbours fast, with filtering on metadata.
→ Qdrant, run embedded (local files, no server) or in memory for tests

**ANN / HNSW**
Approximate nearest neighbour search. HNSW (Hierarchical Navigable Small World) is the graph index most vector databases use, including Qdrant. It trades a little accuracy for much more speed.

**Sparse retrieval / lexical search**
Search on exact words, using term statistics.

**BM25**
The classic lexical ranking function. It scores a document higher when it contains rare query terms, with diminishing returns for repeats and a correction for document length.
→ `HybridRetriever._bm25` using `rank_bm25`

**Hybrid search**
Combining dense and sparse retrieval so you get both meaning and exact-term matching.
→ `HybridRetriever.search`

**Reciprocal Rank Fusion (RRF)**
A way to merge ranked lists. Each document gets `Σ 1 / (k + rank)` over the lists it appears in, with `k = 60`. It uses ranks, not raw scores, so lists with different score scales can be combined.
→ inside `HybridRetriever.search`

**Metadata filtering**
Restricting search with structured fields, e.g. only `regulation = gdpr`.
→ Qdrant payload filter + the same filter applied to BM25 results

**Bi-encoder vs cross-encoder**
A *bi-encoder* embeds query and document separately (fast, used for search). A *cross-encoder* reads them together and outputs a relevance score (more accurate, much slower).

**Reranker**
A cross-encoder applied only to the shortlist from the first-stage search.
→ `_load_reranker`, model `Xenova/ms-marco-MiniLM-L-6-v2`

**Top-k**
How many results to keep at a stage.
→ 20 vector + 20 BM25 candidates → final 6 per query

**Recall vs precision**
*Recall*: did we find the passages we needed? *Precision*: how much of what we found is useful? Retrieval stages favour recall; reranking and grading improve precision.

**Deduplication**
Removing passages already seen, so retries add new evidence instead of repeating old.
→ `retrieve` skips IDs already in `relevant`

---

## Models and inference

**Ollama**
A tool that downloads and runs open-weight LLMs locally behind a simple HTTP API.
→ `OllamaLLM` in `llm.py`; default model `qwen2.5:7b`

**Open-weight model**
A model whose weights you can download and run yourself (e.g. Qwen, Llama), as opposed to API-only models.

**ONNX / FastEmbed**
ONNX is a portable model format with a fast CPU runtime. FastEmbed runs embedding and reranking models in ONNX, so no PyTorch or GPU is needed.
→ `FastEmbedder`, reranker

**Temperature**
Randomness of generation. 0 = most deterministic, which is what you want for grading and verification.
→ `LLM_TEMPERATURE=0`

**JSON mode / structured output**
Forcing the model to reply in machine-readable JSON so code can act on the result.
→ `json_mode=True` for router, grader, rewriter and verifier; `parse_json` handles imperfect output

**Fast model vs main model**
Use a small, cheap model for simple control decisions and a stronger one for writing. Reduces latency and cost.
→ `LLM_FAST_MODEL`, `fast=True` calls

**Quantization**
Storing model weights at lower precision (e.g. 4-bit) so they fit in less memory and run faster, with a small quality loss. Ollama models are usually quantized.

**Latency**
Time per request. Each LLM call adds latency, which is the main cost of an agentic design.
→ `ms` per step in the trace; `latency_s` in evals

---

## LangGraph

**LangGraph**
A library for building LLM workflows as graphs with state, branches and loops.

**StateGraph**
A graph whose nodes read and update a shared state object.
→ `LexAgent.build()`

**Node**
A function that takes the state and returns the keys it changes.
→ `route`, `retrieve`, `grade`, `rewrite`, `web_search`, `generate`, `verify`, `finalize`

**Edge / conditional edge**
An edge always goes to the next node. A conditional edge calls a function that returns the name of the next node.
→ `after_route`, `after_grade`, `after_verify`

**Reducer**
A rule for merging a node's output into the state. The default overwrites; `operator.add` appends.
→ `trace: Annotated[list, operator.add]` in `state.py`

**Recursion limit**
LangGraph's cap on the number of steps in one run, a safety net against infinite loops.
→ `recursion_limit=40` in `run()`

**START / END**
Special nodes marking where the graph begins and stops.

---

## Evaluation

**Golden set**
A fixed set of questions with known correct outcomes, used to measure changes over time.
→ `evals/golden.jsonl` (33 questions)

**Context recall**
Share of the expected articles that appeared anywhere in what the system retrieved. Measures retrieval.
→ `run_eval.py`

**Citation recall**
Share of the expected articles that the final answer actually cites. Measures the end-to-end result.

**Faithfulness**
Whether every claim in the answer is supported by the provided sources. The opposite of hallucination.
→ `--judge` flag in `run_eval.py`

**LLM-as-judge**
Using an LLM to grade outputs. Cheap and scalable, but the judge can be wrong or biased, so spot-check by hand.

**Scope accuracy**
Whether off-topic questions are correctly refused.

**Ablation**
Removing one component to measure its contribution, e.g. evaluating with and without the reranker.

**Ragas / DeepEval**
Popular open-source RAG evaluation libraries. On the roadmap; the current metrics are dependency-free.

**Regression test**
A test that catches when a change breaks something that used to work.
→ `tests/` run in CI on every push

---

## Safety and reliability

**Hallucination**
A fluent but unsupported or false statement.
→ prevented by answer-only-from-sources prompting, citations and the verifier

**Guardrails**
Rules that keep the system within safe behaviour.
→ out-of-scope refusal, "I won't guess" when evidence is missing, the not-legal-advice disclaimer

**Prompt injection**
Text inside retrieved documents or web pages that tries to give the model instructions. A risk mainly for the web search tool; mitigated by treating sources as data in the prompts. A good topic to discuss as future hardening.

**Graceful degradation**
When an optional part fails, the system still works. The reranker and web search are both optional.
→ `_load_reranker` returns `None` on failure; `web_search` returns `[]`

**Determinism in tests**
Tests use `FakeLLM` (scripted replies) and `HashEmbedder` (no model download), so they run offline in under a second and give the same result every time.
→ `tests/`

---

## EU regulation terms

**EUR-Lex**
The EU's official online database of legal texts.

**CELEX number**
EUR-Lex's unique ID for a document, e.g. `32024R1689` for the AI Act.

**Regulation (EU)**
A law that applies directly in all member states without national implementation.

**Recital**
Numbered "Whereas" paragraphs at the start of a regulation that explain its purpose. They help interpretation but aren't binding rules themselves.

**Article**
A binding provision in the main body.

**Annex**
An appendix with detailed lists, such as the AI Act's Annex III list of high-risk use cases.

**AI Act**
Regulation (EU) 2024/1689. Regulates AI systems by risk level: prohibited practices, high-risk systems, transparency obligations, general-purpose AI models.

**High-risk AI system**
An AI system subject to the AI Act's strictest requirements, e.g. one listed in Annex III such as recruitment and CV screening.

**Provider / deployer** (AI Act)
The *provider* develops an AI system and places it on the market. The *deployer* uses it under its own authority.

**GPAI (general-purpose AI) model**
A model, such as a large language model, that can perform many different tasks; it has its own set of obligations under the AI Act.

**GDPR**
Regulation (EU) 2016/679, the General Data Protection Regulation.

**Controller / processor** (GDPR)
The *controller* decides why and how personal data is processed. The *processor* processes it on the controller's behalf.

**DPIA (Data Protection Impact Assessment)**
A risk assessment the GDPR requires before high-risk processing (Art. 35).

**Automated decision-making** (GDPR Art. 22)
Decisions made solely by automated means that significantly affect a person, e.g. automatic rejection of job applicants.

**DSA**
Regulation (EU) 2022/2065, the Digital Services Act. Rules for online intermediaries and platforms.

**VLOP (Very Large Online Platform)**
A platform with very many EU users that the DSA subjects to extra obligations such as systemic risk assessments.
