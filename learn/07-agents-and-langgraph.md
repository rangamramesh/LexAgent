# Lesson 07: Agents and LangGraph

🎯 **Goal:** Understand what makes a system "agentic", learn the core agent design patterns, and build your own small LangGraph graph with a loop.

⏱️ **Time:** 3–4 hours · **Exercise:** `python learn/exercises/ex07_tiny_langgraph.py`

---

## Step 1: What is an AI agent?

🧠 A normal program follows a fixed path you wrote. An **agent** lets an LLM **decide what happens next**, based on what it observes, in a loop:

```
        ┌──────────────────────────────┐
        ▼                              │
   observe ──► think/decide ──► act ───┘   (until the goal is reached or a limit is hit)
```

There's a **spectrum of autonomy**, and that's the important nuance:

| Level | Who decides the steps? | Example |
|---|---|---|
| Plain LLM call | You (one step) | "Summarise this" |
| **Workflow** | You, fixed path in code | naive RAG: retrieve → generate |
| **Agentic workflow** | You draw the map; the LLM picks the road at each junction | **LexAgent** |
| Autonomous agent | The LLM plans everything and picks tools freely | coding agents |

Anthropic's well-known guide *"Building effective agents"* recommends starting with the **simplest** option and adding autonomy only when it measurably helps. LexAgent sits deliberately in the middle: the **graph is fixed and safe**, but the **LLM makes the decisions at each branch**. You can predict, test and debug it.

## Step 2: The core agent design patterns

These five patterns are the vocabulary of agentic AI. LexAgent uses all of them:

| Pattern | Idea | In LexAgent |
|---|---|---|
| **Routing** | Classify the input, send it down the right path | `route` → regulatory or out-of-scope |
| **Planning / decomposition** | Break a big question into sub-questions | `route` writes 1–4 `sub_questions` |
| **Tool use** | The LLM triggers actions such as search or APIs | `retrieve`, `web_search` |
| **Reflection / self-critique** | Check your own work and retry | `grade` (evidence), `verify` (answer) |
| **Corrective loop** | If results are poor, change strategy and try again | `grade` → `rewrite` → `retrieve` |

Others you'll hear about: **multi-agent** (several specialised agents talking to each other), **human-in-the-loop** (pause for human approval), and **memory** (remember past turns). These are covered in lesson 12.

## Step 3: Why a graph?

🧠 Agent logic has branches and loops. Writing it as nested `if`/`while` gets messy fast. **LangGraph** lets you describe it as a **graph**:

- **Nodes** = steps (Python functions)
- **Edges** = which step comes next
- **Conditional edges** = a function that looks at the situation and *chooses* the next step
- **State** = a shared dict that every node reads and updates

**Analogy:** a board game. The **state** is the board, the **nodes** are the moves, and the **edges** are the rules about which move can follow which.

Benefits: you can **draw** it, **trace** every step, **test** each node alone, put **caps** on loops, and later add **checkpointing** (save/resume) and **human approval** almost for free.

## Step 4: The four LangGraph building blocks

### 4a. State: a TypedDict

```python
class State(TypedDict, total=False):
    topic: str
    draft: str
    attempts: int
    log: Annotated[list[str], operator.add]
```

**Crucial rule:** a node returns **only the keys it wants to change**. LangGraph **merges** that into the state. By default a new value **replaces** the old one.

`Annotated[list[str], operator.add]` declares a **reducer**: for this key, *append* instead of replace. LexAgent uses this for `trace`, so every node can add its own log line without erasing the others.

### 4b. Nodes: functions

```python
def write(state: State) -> dict:
    n = state.get("attempts", 0) + 1
    return {"draft": "...", "attempts": n, "log": [f"write #{n}"]}   # partial update
```

### 4c. Edges: fixed and conditional

```python
g.add_edge("write", "check")                                    # always write → check
g.add_conditional_edges("check", after_check, ["write", "done"])  # after_check() returns the next node's name

def after_check(state) -> str:
    if state["approved"] or state["attempts"] >= 5:    # ALWAYS cap loops
        return "done"
    return "write"
```

### 4d. Compile and invoke

```python
app = g.compile()
result = app.invoke({"topic": "...", "log": []})   # runs until END; returns the final state
```

`START` and `END` are special built-in nodes for the entry and the exit.

## ▶️ Run it

```bash
python learn/exercises/ex07_tiny_langgraph.py
```

The tiny graph writes a draft, checks it, loops back while it's too short, then finishes. It also prints a **Mermaid** diagram of itself. Paste that into https://mermaid.live to see the picture.

**This tiny graph has exactly the same shape as LexAgent's `generate → verify → generate` loop.** Understand this file and lesson 08 will feel familiar.

## Step 5: Safety rails every agent needs

1. **Loop caps.** Count attempts in the state and stop at a maximum. LexAgent: `max_retrieval_attempts = 3`, `max_generation_attempts = 2`.
2. **Recursion limit.** LangGraph stops any run after N steps and raises `GraphRecursionError`. LexAgent passes `{"recursion_limit": 40}`.
3. **Safe defaults.** When the LLM's JSON is broken, fall back to something reasonable (`parse_json` default).
4. **Honest exit.** A path that ends with "I don't know" instead of forcing an answer.

## ✍️ Your turn

1. Do tasks a), b) and c) at the bottom of the exercise file. Task a) shows you `GraphRecursionError`. Task b) shows what happens without a reducer.
2. Build a new graph from scratch, without looking: a "number guesser". The state holds `target=7` and `guess`. A node `guess` increases the guess by 1. An edge function sends it back to `guess` until `guess == target`. Cap it at 20 attempts.
3. Draw the graph from task 2 on paper with boxes and arrows.

## 💬 Interview corner

<details><summary>What makes your system "agentic" rather than a pipeline?</summary>

The LLM makes control-flow decisions at runtime: it routes the question, plans sub-queries, judges whether the evidence is sufficient (which decides whether to rewrite and search again), and verifies its own answer (which decides whether to regenerate). The set of possible paths is fixed in a graph, but which path is taken depends on the model's judgement of the current state.
</details>

<details><summary>Agent vs workflow, and which did you choose?</summary>

A workflow follows a predefined code path; an agent lets the model direct its own process and tool use. I chose a constrained agentic workflow: explicit graph, LLM-driven branches, hard caps. Compliance answers need predictability, testability and traceability more than open-ended autonomy.
</details>

<details><summary>Why LangGraph rather than plain Python or another framework?</summary>

Plain Python works for a few steps, but loops and branches become tangled. LangGraph gives explicit state, conditional edges, reducers, recursion limits and visualisation, plus built-in checkpointing and human-in-the-loop interrupts that I can add later. Nodes are plain functions, so there's little lock-in. Alternatives include CrewAI, LlamaIndex workflows, Google ADK and the OpenAI or Claude Agent SDKs.
</details>

<details><summary>How do you stop an agent from looping forever?</summary>

Attempt counters in the state checked by the edge functions, a global recursion limit on the graph run, and a defined "give up honestly" exit path. Also timeouts on LLM calls.
</details>

## ✅ Checklist

- [ ] I can explain the autonomy spectrum and where LexAgent sits.
- [ ] I can name and explain 5 agent design patterns.
- [ ] I can explain state, node, edge, conditional edge and reducer.
- [ ] I built the number-guesser graph myself.
- [ ] I can list 4 safety rails for agents.

➡️ Next: [Lesson 08: The LexAgent graph, node by node](08-lexagent-graph-walkthrough.md)
