# Lesson 10: Evaluation ("evals")

🎯 **Goal:** Understand how to *measure* the quality of an AI system, how LexAgent's eval harness works, and how to produce real numbers for your README. This is the skill hiring managers say candidates most often lack.

⏱️ **Time:** 3 hours · **Exercise:** `python learn/exercises/ex10_mini_eval.py`

---

## Step 1: Why evals matter

🧠 "I tried a few questions and it looked good" is **not** evidence. LLM systems change behaviour when you edit a prompt, swap a model or change chunking, often in ways you don't notice. An **eval** is a repeatable test set plus metrics, so every change can be compared with numbers.

Evals answer questions like:
- Is the agent actually better than naive RAG? By how much? At what latency cost?
- Did my prompt change help, or break something else?
- Is the cheaper model good enough?

## Step 2: The golden dataset

🔎 Open `evals/golden.jsonl`. It has 33 lines like:

```json
{"id": "ai02", "question": "Is an AI system that filters job applications considered high-risk?", "expected": ["AI Act, Art. 6", "AI Act, Annex III"]}
```

Each item is a question plus the **articles a correct answer must rely on**. Some are marked `"out_of_scope": true` (the right behaviour is to refuse). Categories cover the AI Act, GDPR, DSA, multi-regulation and out-of-scope questions.

🧠 A good golden set is **realistic** (questions real users ask), **varied** (easy, hard, multi-part, trick questions), **labelled with care** (wrong labels give wrong conclusions), and **grows** whenever you find a new failure in the wild.

## Step 3: The metrics

| Metric | Question it answers | How it's computed |
|---|---|---|
| **context_recall** | Did retrieval **find** the right articles? | Share of `expected` citations among everything retrieved |
| **citation_recall** | Did the final answer **cite** them? | Share of `expected` citations among the answer's cited sources |
| **faithfulness** (with `--judge`) | Is every claim **supported** by the sources? | An LLM judge (the VERIFIER prompt) checks each answer; share that pass |
| **scope_accuracy** | Does it **refuse** off-topic questions? | Share of out-of-scope items correctly refused |
| **latency_s** | How **slow** is it? | Mean seconds per question |

Two families of checks are used here:
- **Code-based checks** (recall, scope, latency): exact, cheap, objective. **Write these first.**
- **LLM-as-judge** (faithfulness): handles open-ended quality, but the judge can be wrong too. It should be validated against human judgements.

> 💡 Retrieval metrics and answer metrics separate *where* a problem is. Low context_recall means fix retrieval (chunking, search). Good context_recall but low citation_recall means fix generation or grading.

## Step 4: How the harness works

🔎 `evals/run_eval.py`:

1. Loads the golden set.
2. For each **system** (`naive`, `agentic`), for each question:
   - runs it and times it,
   - collects what was **retrieved** and what was **cited**,
   - computes the metrics above,
   - optionally asks the judge about faithfulness.
3. Averages per system and prints a **Markdown table**.
4. Saves `evals/results/<timestamp>.json` (full details) and `.md` (the table).

Note how `evaluate()` treats the two systems with the same metrics. That's what makes the comparison fair.

## ▶️ Run it offline (understand the mechanics)

```bash
python learn/exercises/ex10_mini_eval.py
```

This runs the **real** harness with the fake LLM on 3 questions. The numbers mean nothing about quality (the fake model is scripted), but you'll see exactly what the harness prints and produces.

## Step 5: Run it for real (after lesson 11)

Once you have Ollama and the index set up (lesson 11):

```bash
python evals/run_eval.py --limit 5      # quick smoke test first (a few minutes)
python evals/run_eval.py                # all 33 questions, both systems (can take 30-60+ min on a laptop)
python evals/run_eval.py --judge        # plus faithfulness (slower)
```

Then **paste the table into the README**, replacing the `_run me_` rows. That's **Project 1** in lesson 12, and the single biggest improvement to this repo as a portfolio piece.

## Step 6: Reading results like an engineer

When you have numbers, ask:
1. **Is the difference real?** 33 questions is small. A 0.03 gap may be noise. Look at *which* questions changed.
2. **Look at failures, not averages.** Open the JSON, find questions with recall 0, and read the trace. This is called **error analysis**, and it's where improvements come from.
3. **Trade-offs.** If the agent improves citation_recall by 0.2 but takes 4× longer, is it worth it? For compliance research, probably yes. Say so explicitly.
4. **Record the setup.** Model, embedding model and date are saved in the JSON. Results without the setup can't be reproduced.

## ✍️ Your turn

1. Do the tasks in the exercise file.
2. Write 5 new golden questions of your own in a scratch file (same format). Include one tricky multi-regulation question and one out-of-scope one.
3. Explain the difference between context_recall and citation_recall to an imaginary interviewer.

## 💬 Interview corner

<details><summary>How do you evaluate your agent?</summary>

A 33-question golden set labelled with the articles each answer should rely on, including out-of-scope traps. The harness runs naive RAG and the agent on the same set and reports context recall (did retrieval find the right articles), citation recall (did the answer cite them), faithfulness via an LLM judge, scope accuracy and latency. Results are saved as JSON with the model config so runs are comparable.
</details>

<details><summary>What are the risks of LLM-as-judge?</summary>

Judges can be biased (towards longer answers, or towards their own style), inconsistent, and fooled by confident wording. Mitigations: binary, specific criteria instead of vague 1–10 scores; code-based checks wherever possible; validating the judge against a sample of human labels; and using a different or stronger model as judge.
</details>

<details><summary>How would you evaluate in production?</summary>

Offline: run the golden set in CI on every prompt or model change and block regressions. Online: trace every request (e.g. Langfuse), sample conversations for human review, track user feedback (thumbs up or down), monitor latency, cost and refusal rate, and add every new real failure to the golden set.
</details>

<details><summary>Why evaluate retrieval separately from generation?</summary>

To locate failures. If the right article was never retrieved, no prompt can fix the answer, so I need to fix chunking or search. If it was retrieved but not cited, the problem is grading or generation.
</details>

## ✅ Checklist

- [ ] I can explain why "it looked good" is not an evaluation.
- [ ] I can define all 5 metrics and say which are code-based and which use a judge.
- [ ] I ran the offline mini-eval and understood the output.
- [ ] I wrote 5 golden questions of my own.
- [ ] I can explain error analysis.

➡️ Next: [Lesson 11: Running it for real](11-running-for-real.md)
