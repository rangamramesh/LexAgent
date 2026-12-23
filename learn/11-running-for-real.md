# Lesson 11: Running it for real (Ollama, CLI, API, UI, Docker)

🎯 **Goal:** Run LexAgent end to end with a real local model, use all three interfaces, and understand how it's packaged for deployment.

⏱️ **Time:** 3 hours (plus download time) · **Needs:** about 5–8 GB free disk space; 8 GB+ RAM recommended

---

## Step 1: Install a free local LLM with Ollama

🧠 **Ollama** runs open-source LLMs on your own computer and exposes them on `http://localhost:11434`. That's exactly what `OllamaLLM` in `llm.py` calls. No account, no API key, no cost.

1. Download and install from https://ollama.com
2. Pull a model:
   ```bash
   ollama pull qwen2.5:7b          # ~4.7 GB, the default in .env.example
   # Low on RAM? Use a 3B model instead and set LLM_MODEL accordingly:
   # ollama pull qwen2.5:3b
   ```
3. Test it: `ollama run qwen2.5:7b "Say hello in one sentence"`

## Step 2: Configure LexAgent

```bash
cp .env.example .env               # Windows: copy .env.example .env
pip install -e ".[ui,dev]"         # add the Streamlit UI extra
```

Open `.env` and check `LLM_MODEL` matches the model you pulled. Tip: set `LLM_FAST_MODEL=qwen2.5:3b` (after pulling it) to make routing and grading faster.

## Step 3: Build the index (`lexagent ingest`)

```bash
lexagent ingest
```

What happens (you know all of this now):
1. `download_all` fetches the AI Act, GDPR and DSA from EUR-Lex into `data/raw/` (lesson 03).
2. `chunk_regulation` cuts each into articles, recitals and annexes and prints the counts.
3. Chunks are saved to `data/chunks.jsonl`.
4. `HybridRetriever.build` embeds every chunk with the real model (first run downloads it) and stores them in `data/qdrant/` (lesson 04).

> If it says EUR-Lex returned an unexpected page, follow the printed instructions: open the URL in your browser, save the page as `data/raw/<id>.html`, and run `lexagent ingest` again.

## Step 4: Ask questions (CLI)

```bash
lexagent ask "Is a CV-screening tool high-risk under the AI Act?" --trace
lexagent ask "When do I need a data protection impact assessment?" --trace
lexagent ask "Best pizza in Berlin?" --trace
```

`--trace` prints every node with its time in milliseconds. Compare the paths with the map from lesson 08. Which step is slowest? (Usually `generate`.)

🔎 **How the CLI works:** `lexagent/cli.py` uses `argparse` **sub-commands** (`ingest`, `ask`, `serve`). Each has a function (`cmd_ingest`, …) attached with `set_defaults(fn=...)`, and `main()` calls `args.fn(args)`. Errors like "Ollama not running" are caught and printed as one clean line instead of a stack trace.

## Step 5: The REST API (FastAPI)

```bash
lexagent serve
```

Open **http://127.0.0.1:8000/docs**. FastAPI generates an interactive page from the code. Try `POST /ask` with "Try it out".

🔎 `lexagent/api.py`:
- `AskRequest`, `SourceOut`, `AskResponse` are **Pydantic models**. They validate input (`min_length=3`) and define the exact JSON shape of responses. That's also where the docs page comes from.
- `GET /health` is a liveness check, which deployment platforms use to see if the app is up.
- `POST /ask` calls `run()` and turns setup errors into **HTTP 503** ("service unavailable") with a clear message.

Try it from the terminal too:
```bash
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
     -d '{"question": "What does Art. 22 GDPR say?"}'
```

## Step 6: The web UI (Streamlit)

```bash
streamlit run app/streamlit_app.py
```

🔎 `app/streamlit_app.py` (about 50 lines): example-question buttons, a chat input, an expandable **status box showing each agent step** from the trace, the answer, and each source with a link to EUR-Lex. `@st.cache_resource` builds the graph once instead of on every click.

## Step 7: Docker

🧠 **Docker** packages your app plus its exact environment into an **image** that runs the same anywhere: your laptop, a server or the cloud.

🔎 `Dockerfile`: start from `python:3.12-slim`, copy the code, `pip install`, expose ports 8000 (API) and 8501 (UI), and by default run `lexagent serve`.

🔎 `docker-compose.yml` runs **three services together**: `ollama` (the model server), `api` and `ui`. Note `OLLAMA_BASE_URL: "http://ollama:11434"`. Inside Docker, containers reach each other by **service name**, not `localhost`. The `data/` folder is mounted so the index survives restarts.

```bash
docker compose up -d ollama
docker compose exec ollama ollama pull qwen2.5:7b
docker compose run --rm api lexagent ingest
docker compose up api ui
```

## Step 8: Switching to a hosted model (optional)

Have Anthropic API credits? In `.env`:

```
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL=claude-sonnet-5-5
LLM_FAST_MODEL=claude-haiku-5-5
```

No code changes needed. That's the payoff of the `LLM` Protocol. Never commit your `.env`; it's in `.gitignore`.

## ✍️ Your turn

1. Run all three interfaces and ask the same question in each.
2. Run `python evals/run_eval.py --limit 5` and look at the numbers (full run in lesson 12, Project 1).
3. Set `MAX_RETRIEVAL_ATTEMPTS=1` in `.env`, ask a hard question with `--trace`, and compare the path. Change it back afterwards.
4. Find the slowest step for 3 questions and note it. That's your first performance insight.

## 💬 Interview corner

<details><summary>How is the project deployed?</summary>

It's packaged as a Docker image with a FastAPI service (`/ask` and `/health`) and a Streamlit UI. docker-compose runs Ollama, the API and the UI together, with the index on a mounted volume. The LLM provider is a config switch, so the same image can use a local model or a hosted API.
</details>

<details><summary>Why FastAPI?</summary>

Typed request and response models with Pydantic give validation and auto-generated OpenAPI docs for free. It's fast, async-capable, and standard for Python ML services. Testing is easy with `TestClient`.
</details>

<details><summary>What would you change for production?</summary>

Async endpoints and streaming responses; a Qdrant server instead of embedded; auth and rate limiting; request tracing and cost logging; caching of frequent questions; a hosted or GPU-served model for latency; health checks that also verify the model and index; and CI that runs evals before deploys. See [docs/INTERVIEW_PREP.md](../docs/INTERVIEW_PREP.md) section 5.
</details>

## ✅ Checklist

- [ ] Ollama is installed and a model answers.
- [ ] `lexagent ingest` built the index.
- [ ] I asked questions via CLI (`--trace`), API (`/docs`) and UI.
- [ ] I can explain the Dockerfile and why compose uses `http://ollama:11434`.
- [ ] I ran a 5-question eval with the real model.

➡️ Next: [Lesson 12: Next-step projects](12-next-step-projects.md)
