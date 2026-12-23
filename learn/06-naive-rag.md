# Lesson 06: Naive RAG, the baseline

🎯 **Goal:** Understand Retrieval-Augmented Generation in its simplest form, and exactly where it breaks. That's the motivation for the agent.

⏱️ **Time:** 1–2 hours · **Exercise:** `python learn/exercises/ex06_naive_rag.py`

---

## Step 1: What RAG is

🧠 **R**etrieval-**A**ugmented **G**eneration = *look it up, then answer*.

```
question ──► retrieve top-k chunks ──► paste them into the prompt ──► LLM writes the answer
```

**Analogy:** an open-book exam. The model is a smart student who hasn't read *your* book. RAG hands them the right pages before they answer.

Why it's used everywhere:
- The model can answer about **private or recent** documents it was never trained on.
- Answers can **cite** their sources, so users can check them.
- You update knowledge by **re-indexing documents**, not retraining a model.

## Step 2: The whole naive pipeline is 7 lines

🔎 Open `lexagent/naive.py`:

```python
def naive_answer(question, llm, retriever, k=6):
    hits = retriever.search(question, k=k, rerank=False)                          # 1. retrieve ONCE
    sources = [{"citation": h.chunk.citation, "title": h.chunk.title, "text": h.chunk.text} for h in hits]
    answer = llm.chat(P.ANSWER, f"Question: {question}\n\nSources:\n{_fmt_sources(sources)}")  # 2. generate ONCE
    used = {int(n) for n in CITE_RE.findall(answer) if 1 <= int(n) <= len(sources)}  # 3. which [n] were cited?
    return {"answer": answer, "contexts": sources, "sources": [sources[n - 1] for n in sorted(used)]}
```

Step by step:

1. **Retrieve** the top `k` chunks with the hybrid search from lesson 05.
2. **Format** them as numbered sources using `_fmt_sources` (from `graph.py`):
   ```
   [1] AI Act, Art. 6 | Classification rules for high-risk AI systems
   An AI system referred to in Annex III shall be considered to be high-risk...

   [2] AI Act, Annex III | ...
   ```
3. **Generate**: system prompt = `ANSWER` (rules: only use sources, cite with [n]); user prompt = question + sources.
4. **Extract citations**: `CITE_RE = r"\[(\d+)\]"` finds every `[n]` in the answer. Numbers outside the valid range are ignored. A model citing `[9]` when there are only 6 sources is a mini-hallucination, and we drop it.

## ▶️ Run it

```bash
python learn/exercises/ex06_naive_rag.py
```

You'll see the exact passages retrieved, the **exact prompt** the LLM received, and the answer with its cited sources. Seeing the real prompt is the most useful habit in AI engineering. **When an answer is bad, look at the prompt first.**

## Step 3: Where naive RAG fails

🧠 Naive RAG trusts retrieval blindly. It breaks when:

| Failure | Example | What an agent can do |
|---|---|---|
| **Wrong vocabulary** | User asks about "hiring bots"; the law says "recruitment or selection of natural persons" | Notice weak evidence, **rewrite** the query |
| **Multi-part questions** | "What do the AI Act *and* GDPR require for CV screening?" | **Plan** sub-questions, search each |
| **Irrelevant passages** | Top 6 includes off-topic chunks that confuse the model | **Grade** and drop them |
| **Hallucinated claims** | Answer invents a fine amount not in any source | **Verify** claims, regenerate |
| **Off-topic questions** | "Best pizza in Berlin?" still gets a "legal" answer | **Route**: refuse out-of-scope |
| **Nothing relevant exists** | Model guesses anyway | **Give up honestly** |

LexAgent keeps `naive.py` on purpose as a **baseline**. The evaluation (lesson 10) runs both systems on the same questions to *measure* what the agent adds. **If you can't show the agent beats the baseline, you can't justify its extra cost and latency.** Interviewers love this point.

## ✍️ Your turn

1. Do the tasks in the exercise file.
2. Write down three questions where you think naive RAG would fail with LexAgent's data, and say which agent step would fix each.
3. Explain RAG to a non-technical friend in two sentences.

## 💬 Interview corner

<details><summary>What is RAG and why not just fine-tune the model?</summary>

RAG retrieves relevant documents at question time and puts them in the prompt. Compared with fine-tuning, it handles changing or private data (just re-index), provides citations for verification, is far cheaper, and reduces hallucination by grounding. Fine-tuning is better for teaching style, format or a skill, not for injecting facts that change.
</details>

<details><summary>What are the main failure modes of RAG?</summary>

Retrieval misses (vocabulary mismatch, bad chunking), irrelevant context distracting the model, multi-hop questions that need several searches, hallucinations not supported by the context, and answering out-of-scope questions anyway. Each failure maps to a fix: query rewriting, grading, planning, verification and routing.
</details>

<details><summary>Why keep a naive baseline in the repo?</summary>

To prove the agentic design is worth its extra LLM calls. The eval harness runs naive and agentic RAG on the same golden set and compares context recall, citation recall, faithfulness and latency.
</details>

## ✅ Checklist

- [ ] I can explain RAG with the open-book-exam analogy.
- [ ] I can walk through `naive.py` line by line.
- [ ] I looked at the real prompt in the exercise output.
- [ ] I can name 6 failure modes of naive RAG and the agent step that fixes each.

➡️ Next: [Lesson 07: Agents and LangGraph](07-agents-and-langgraph.md)
