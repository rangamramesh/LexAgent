# Lesson 02: LLMs and prompts

🎯 **Goal:** Understand what an LLM really is from an engineer's point of view, how LexAgent talks to one, and how prompts control its behaviour.

⏱️ **Time:** 2–3 hours · **Exercise:** `python learn/exercises/ex02_llm_basics.py`

---

## Step 1: An LLM is a function

🧠 Forget the hype for a moment. To you as an engineer, a Large Language Model is a **function**:

```
text in  ──►  [ LLM ]  ──►  text out
```

Inside, it predicts the next word (more exactly, the next **token**, a piece of a word), over and over, based on patterns learned from huge amounts of text. Four practical consequences:

1. **It can be wrong with confidence.** Making things up is called **hallucination**. LexAgent's verifier exists because of this.
2. **It only knows what it was trained on, plus what you put in the prompt.** It has never read your company's documents. That's why we use **RAG** (lesson 06): we *paste* the relevant text into the prompt.
3. **The input has a size limit**, called the **context window**. You can't paste a whole library, so we have to *select* the best passages (lessons 03–05).
4. **Output varies.** **Temperature** controls randomness. LexAgent uses `0.0` (most predictable), because we want consistent, factual answers.

## Step 2: Chat messages: system and user

🧠 Modern LLM APIs take a list of **messages**, each with a **role**:

| Role | Purpose | Example |
|---|---|---|
| `system` | Rules and identity. *How* to behave. | "You are a GRADER. Return JSON." |
| `user` | The actual input for this call | "Question: … Passages: [1] … [2] …" |
| `assistant` | The model's earlier replies (in multi-turn chat) | |

LexAgent always sends **one system message plus one user message**. Each call is independent; the model has no memory between calls. **The agent's memory is the state** (lesson 07), not the model.

🔎 **In the code:** `lexagent/llm.py` → `OllamaLLM.chat`:

```python
body = {
    "model": self.s.fast_model if fast else self.s.llm_model,   # (1) which model
    "messages": [{"role": "system", "content": system},          # (2) the two messages
                 {"role": "user", "content": user}],
    "stream": False,                                             # (3) wait for the full reply
    "options": {"temperature": self.s.llm_temperature},          # (4) 0.0 = deterministic
}
if json_mode:
    body["format"] = "json"                                      # (5) force valid JSON output
```

Note (1): **two models**. Small "control" jobs (routing, grading, verifying) can use a *fast, cheap* model, and the final answer uses the *better* one. This is a real production cost trick. It's an interview talking point.

## Step 3: One interface, many providers

🧠 LexAgent supports three LLM "providers" behind one tiny interface (the `LLM` Protocol from lesson 01):

```
            ┌── OllamaLLM     (free, runs on your laptop)
LLM.chat ───┼── AnthropicLLM  (Claude via API, paid)
            └── FakeLLM       (a scripted function, for tests)
```

`get_llm()` picks one based on the `LLM_PROVIDER` setting. **The agent code never knows which one it's using.** This is called **dependency injection**: you hand the agent its LLM instead of letting it create one.

🔎 **In the code:** read `get_llm()` and `FakeLLM` in `lexagent/llm.py`. `FakeLLM` is only ten lines: it calls your `handler` function and records the call in `self.calls`.

## Step 4: Structured output (JSON) and `parse_json`

🧠 When the *program* needs the model's answer (not a human), we ask for **JSON**, so code can read fields like `"sufficient": true`. But models are messy. They wrap JSON in ```` ``` ```` fences or add "Sure! Here you go:". `parse_json` handles that:

1. Strip code fences.
2. Try `json.loads`.
3. If that fails, find the first `{ … }` in the text and try again.
4. If everything fails, return the **default** you gave it.

The default matters. In `graph.py` the router call is:

```python
out = parse_json(self.llm.chat(P.ROUTER, question, json_mode=True, fast=True),
                 {"route": "regulatory", "regulations": [], "sub_questions": []})
```

If the model returns garbage, the agent falls back to "treat it as a regulatory question and search everything" instead of crashing. **Always design for the model misbehaving.**

## Step 5: Prompts are code

🧠 A **prompt** is the instruction text. In LexAgent all prompts live in one file, `lexagent/agent/prompts.py`, so they're easy to review, version and test, just like code.

Open it now and read each prompt. Notice the patterns:

| Pattern | Example in `prompts.py` | Why |
|---|---|---|
| **Give a role** | "You are LexAgent's GRADER" | Focuses the model on one job |
| **One job per prompt** | ROUTER, GRADER, REWRITER, ANSWER, VERIFIER | Small jobs are more reliable than one giant prompt |
| **Exact output format** | `Return JSON: {"relevant": [...], "sufficient": true\|false, ...}` | Code can parse it |
| **Ground in sources** | "Answer ONLY from the numbered sources" | Reduces hallucination |
| **Cite** | "Cite every factual claim … e.g. [1]" | Makes answers checkable |
| **Allow "I don't know"** | "If the sources do not cover part of the question, say so" | Honest failure beats invention |
| **Domain vocabulary** | REWRITER: use words like "provider", "deployer", "Annex III" | Better searches |

> `{{` and `}}` inside an f-string produce literal `{` `}`. That's why the ROUTER prompt has doubled braces.

## ▶️ Run it

```bash
python learn/exercises/ex02_llm_basics.py
```

Read the output section by section: plain reply, JSON reply, `parse_json` rescuing messy output, and `llm.calls` recording every call. If you later install Ollama (lesson 11), run it again with `--real`.

## ✍️ Your turn

1. Do the two "YOUR TURN" tasks at the bottom of the exercise file.
2. Rewrite the GRADER prompt in your own words in your notes. What would break if you removed the line `Return JSON: …`?
3. Why does the ANSWER prompt say "You provide research support, not legal advice"? Think about product risk.

## 💬 Interview corner

<details><summary>What is hallucination and how does your system reduce it?</summary>

Hallucination is when a model states something false with confidence. LexAgent reduces it in layers: (1) **grounding**: the model answers only from retrieved passages; (2) **citations**: every claim must point to a numbered source; (3) a **grader** throws away irrelevant passages before generation; (4) a **verifier** checks each claim against the sources and triggers regeneration or flags unsupported claims; (5) **honest failure**: if evidence is never sufficient, it says so instead of guessing.
</details>

<details><summary>Why temperature 0?</summary>

For factual, cited answers we want the most likely, repeatable output. Higher temperature adds creativity, which is useful for brainstorming but harmful here. It also makes evaluation more repeatable.
</details>

<details><summary>Why use a smaller model for routing and grading?</summary>

These are short classification-style jobs with strict JSON output. A small model does them well, faster and cheaper. The strong model is saved for writing the final answer. In production this can cut cost and latency a lot.
</details>

<details><summary>How do you get reliable JSON out of an LLM?</summary>

Ask for an exact schema in the prompt, turn on the provider's JSON mode when available, parse defensively (strip fences, extract the first object), and always have a safe default so a bad reply degrades gracefully instead of crashing. Stricter options include provider "structured outputs"/tool calling with a JSON schema, or validating with Pydantic and retrying.
</details>

## ✅ Checklist

- [ ] I can explain an LLM as "text in, text out" and name 4 practical consequences.
- [ ] I know the difference between system and user messages.
- [ ] I can explain why `FakeLLM` exists and what dependency injection means.
- [ ] I can explain what `parse_json` does and why it has a default.
- [ ] I can name 5 prompt patterns used in `prompts.py`.

➡️ Next: [Lesson 03: Chunking](03-chunking.md)
