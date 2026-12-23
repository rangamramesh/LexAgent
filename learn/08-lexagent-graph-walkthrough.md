# Lesson 08: The LexAgent graph, node by node

🎯 **Goal:** Understand `lexagent/agent/graph.py` completely, well enough to draw it from memory and explain every decision. **This is the most important lesson of the course.**

⏱️ **Time:** 4 hours (spread over 2 days) · **Exercise:** `python learn/exercises/ex08_run_lexagent_offline.py`

Open `lexagent/agent/graph.py` and `lexagent/agent/state.py` side by side with this lesson.

---

## Step 1: The map

```mermaid
flowchart LR
    S([START]) --> R[route]
    R -- out of scope --> FIN[finalize]
    R -- regulatory --> RET[retrieve]
    RET --> G{grade}
    G -- sufficient --> GEN[generate]
    G -- not yet, tries left --> RW[rewrite] --> RET
    G -- no tries left, web on --> WEB[web_search] --> GEN
    G -- no tries left, some evidence --> GEN
    G -- no evidence at all --> FIN
    GEN --> V{verify}
    V -- unsupported, tries left --> GEN
    V -- ok or no tries left --> FIN
    FIN --> E([END])
```

Memorise it as a story: **"Route it, find it, judge it (and retry), write it, check it (and retry), wrap it up."**

## Step 2: The state (the agent's notebook)

🔎 `lexagent/agent/state.py` → `AgentState`. Grouped by who writes what:

| Key | Written by | Meaning |
|---|---|---|
| `question` | caller | The user's question |
| `route`, `regulations`, `queries` | route, rewrite | Where to go, which laws, what to search |
| `docs` | retrieve | Candidates from the **latest** search only |
| `relevant` | grade, web_search | **Accumulated** evidence that passed grading |
| `sufficient`, `missing` | grade | Is it enough? If not, what's missing? |
| `attempts`, `gen_attempts` | retrieve, generate | Loop counters for the caps |
| `answer`, `feedback` | generate, verify | Draft answer; verifier's complaints |
| `verified`, `unsupported` | verify | Did the claims check out? |
| `sources` | finalize | Only the sources actually cited |
| `trace` | **every node** | Step log (uses the `operator.add` reducer to append) |

Note the difference between `docs` (this round's search results) and `relevant` (everything good found so far, across rounds). The agent **keeps good evidence** while it searches again for what's missing.

## Step 3: The class structure

```python
class LexAgent:
    def __init__(self, llm, retriever, s=None):   # dependency injection: LLM + retriever handed in
    def route(self, st) / retrieve / grade / rewrite / web_search / generate / verify / finalize   # NODES
    def after_route(self, st) / after_grade / after_verify                                         # EDGE FUNCTIONS
    def build(self)                                                                                # WIRING
```

Every node starts with `t0 = time.perf_counter()` and ends by returning `**_step("name", t0, ...)`. `_step` creates one `trace` entry with the step name, milliseconds taken, and useful details. **Observability is built in from day one.** That's why `lexagent ask --trace` and the Streamlit UI can show every step.

## Step 4: Each node, explained

### Node 1: `route` (routing + planning)

```python
out = parse_json(self.llm.chat(P.ROUTER, st["question"], json_mode=True, fast=True), {default})
regs = [r for r in out.get("regulations") or [] if r in SOURCES]          # only regulations that exist
subs = [q for q in out.get("sub_questions") or [] if ...][:4]              # max 4 sub-questions
route = "out_of_scope" if out.get("route") == "out_of_scope" else "regulatory"
return {"route": route, "regulations": regs, "queries": subs or [st["question"]],
        "attempts": 0, "gen_attempts": 0, "relevant": [], "web_used": False, ...}
```

- One LLM call (fast model) does **two jobs**: decides the route and splits the question.
- **Never trust LLM output blindly.** Regulations are filtered against the known `SOURCES`, sub-questions are capped at 4, and anything odd defaults to "regulatory".
- It **initialises the counters** for the rest of the run.

### Node 2: `retrieve` (tool use)

- Searches for **every query** in `queries`. On the first attempt it also adds the original question.
- **Skips chunks already seen** (`seen` set), so a second round brings new evidence.
- Turns each hit into a `Source` dict (citation, title, text, URL to EUR-Lex).
- Increments `attempts`.

### Node 3: `grade` (reflection on evidence = Corrective RAG)

The LLM (GRADER prompt) sees the question plus numbered passages and returns `{"relevant": [1, 3], "sufficient": true/false, "missing": "..."}`.

```python
idx = {int(n) for n in out.get("relevant", []) if str(n).isdigit() and 1 <= int(n) <= len(docs)}   # validate numbers!
relevant = st.get("relevant", []) + [d for i, d in enumerate(docs, 1) if i in idx]              # accumulate
sufficient = bool(out.get("sufficient")) and bool(relevant)    # can't be "sufficient" with zero evidence
```

This pattern is known as **Corrective RAG (CRAG)**: judge the retrieval before using it.

### Edge: `after_grade` (the most important decision)

```python
if st.get("sufficient"):                              return "generate"     # good enough
if st["attempts"] < self.s.max_retrieval_attempts:    return "rewrite"      # try different words
if self.s.web_search_enabled and not st["web_used"]:  return "web_search"   # last resort (optional)
return "generate" if st.get("relevant") else "finalize"   # answer with partial evidence, or give up honestly
```

### Node 4: `rewrite` (query reformulation)

The REWRITER gets the question, the queries already tried, and **what's missing** (from the grader). It writes 1–3 new queries **in the vocabulary of the law** (e.g. "hiring bots" → "Annex III employment recruitment"). An empty regulation list widens the search to all laws. Then the graph goes back to `retrieve`.

### Node 5: `web_search` (optional fallback tool)

Off by default. It uses DuckDuckGo (`lexagent/agent/tools.py`) and adds results as `kind="web"` sources. Note: web text is **untrusted**, which matters for security (lesson 12, project 5).

### Node 6: `generate`

The ANSWER prompt plus the `relevant` sources. If the verifier complained last time, its `feedback` is appended: *"A reviewer flagged these claims as unsupported. Remove or fix them."* That's **reflection with feedback**: the second draft knows what was wrong with the first.

### Node 7: `verify` (reflection on the answer)

The VERIFIER checks each claim in the draft against the sources and returns `{"supported": bool, "unsupported_claims": [...]}`. Unsupported claims become `feedback` for the next generation.

### Edge: `after_verify`

```python
if st.get("verified") or st["gen_attempts"] >= self.s.max_generation_attempts:
    return "finalize"
return "generate"
```

### Node 8: `finalize`

- Out of scope → polite refusal message.
- No answer → the honest "I couldn't find enough support … so I won't guess."
- Otherwise:
  1. Find which `[n]` the answer really cites and keep **only those** as `sources`.
  2. If the verifier still had complaints after the last try, **append a visible warning** listing them. Transparent, not hidden.
  3. Append the "not legal advice" disclaimer.

## Step 5: Wiring (`build`)

```python
g = StateGraph(AgentState)
for name in ["route", "retrieve", "grade", "rewrite", "web_search", "generate", "verify", "finalize"]:
    g.add_node(name, getattr(self, name))        # getattr(self, "route") == self.route
g.add_edge(START, "route")
g.add_conditional_edges("route", self.after_route, ["retrieve", "finalize"])
g.add_edge("retrieve", "grade")
g.add_conditional_edges("grade", self.after_grade, ["generate", "rewrite", "web_search", "finalize"])
g.add_edge("rewrite", "retrieve")                # the corrective loop
g.add_edge("web_search", "generate")
g.add_edge("generate", "verify")
g.add_conditional_edges("verify", self.after_verify, ["generate", "finalize"])   # the reflection loop
g.add_edge("finalize", END)
return g.compile()
```

Compare it line by line with the map in Step 1. They should match exactly.

`run(question)` at the bottom builds the graph once, caches it, and invokes it with `recursion_limit=40`.

## ▶️ Run it: force every path

The exercise runs the **real** graph, retriever and prompts. Only the LLM is scripted, so you can force each path:

```bash
python learn/exercises/ex08_run_lexagent_offline.py           # happy path: route→retrieve→grade→generate→verify→finalize
python learn/exercises/ex08_run_lexagent_offline.py rewrite   # weak evidence first → rewrite → retrieve again
python learn/exercises/ex08_run_lexagent_offline.py verify    # verifier rejects draft 1 → generate again
python learn/exercises/ex08_run_lexagent_offline.py pizza     # out of scope → route→finalize
```

For each run, read the **live LLM calls** (what each prompt "role" answered) and the **TRACE**, then trace the path on the map with your finger.

> 💡 In `rewrite` mode, the second `grade` shows `relevant: []`. Can you work out why? (Hint: `retrieve` skips chunks already in `relevant`. The two good chunks were kept from round 1, so round 2's *new* candidates were all judged irrelevant, but the accumulated evidence was now marked sufficient.)

## ✍️ Your turn

1. Do tasks a), b) and c) in the exercise file.
2. **Draw the graph from memory** on paper. Check it against Step 1. Repeat tomorrow.
3. **Trace a request out loud:** "The user asks X. First `route` calls the fast model with the ROUTER prompt, which returns… then…" Do the full path for the `verify` mode.
4. Read [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) sections 4, 6 and 7. They should now be easy.
5. Mini change: add a counter `"n_llm_calls"` to the trace in `finalize`. (Hint: it's hard to know inside the graph, which is a good hint that tracing tools exist. See lesson 12.)

## 💬 Interview corner

<details><summary>Walk me through what happens when a user asks a question.</summary>

`route` uses a fast model to classify scope, pick relevant regulations, and break the question into up to 4 sub-queries. `retrieve` runs hybrid search for each. `grade` has the model mark which passages are relevant and whether they're sufficient. If not, `rewrite` reformulates queries in legal vocabulary using what the grader said was missing, and we retrieve again (max 3 tries, optional web fallback). `generate` writes an answer citing [n] sources only. `verify` checks each claim against the sources; unsupported claims are fed back for one regeneration. `finalize` keeps only actually cited sources, flags any still-unverified claims, and adds a disclaimer. Every step logs to a trace.
</details>

<details><summary>What is Corrective RAG?</summary>

A pattern where retrieved documents are evaluated before generation. If they're irrelevant or insufficient, the system corrects course (rewrites the query, searches elsewhere, or uses web search) instead of generating from bad context. In LexAgent that's the grade → rewrite → retrieve loop.
</details>

<details><summary>What happens if the grader or verifier itself is wrong?</summary>

It's a real risk: LLM judges are imperfect. Mitigations: caps so a wrong "insufficient" can't loop forever; a fallback that generates with partial evidence; visible warnings rather than silent deletion; and evaluation against a golden set to measure end-to-end quality. A further step would be to calibrate the judge against human labels.
</details>

<details><summary>How many LLM calls per question, and what does that cost?</summary>

Happy path: 4 (route, grade, generate, verify). Worst case with 3 retrieval attempts and 2 generations: about 1 + 3 + 2 + 2×2 = 10. Most are small calls on the fast model; only generation uses the big one. That's the latency/cost trade-off the eval measures against naive RAG (1 call).
</details>

<details><summary>Why keep `docs` and `relevant` separate?</summary>

`docs` is only the latest search round; `relevant` accumulates graded evidence across rounds. Re-searching therefore adds to good evidence instead of throwing it away, and `retrieve` skips chunks already accepted.
</details>

## ✅ Checklist

- [ ] I can draw the graph from memory, with all edges and conditions.
- [ ] I can explain what every node reads and writes in the state.
- [ ] I ran all 4 modes and traced each path.
- [ ] I can explain Corrective RAG and reflection-with-feedback.
- [ ] I can estimate LLM calls for the best and worst case.

➡️ Next: [Lesson 09: Testing agents](09-testing-agents.md)
