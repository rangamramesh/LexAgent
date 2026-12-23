# Deploy the LexAgent demo to Google Cloud Run (Gemini)

```
 Browser ──HTTPS──▶ Google Cloud Run (container, scales to zero) ──▶ Gemini API (free tier)
                     chat page + API · LangGraph agent · Qdrant + BM25 index · reranker
```

- **Cloud Run** runs the same server image as the AWS option ([`Dockerfile.serve`](../Dockerfile.serve)), with the
  EUR-Lex index and the ONNX embedding and reranker models built in. It serves the chat page at `/` and the
  streaming API at `/ask/stream`.
- **Gemini** is the LLM, called with an API key that Cloud Run reads from Secret Manager.
- **Protection:** max 500 characters per question, 5 questions per minute per visitor, a daily question cap, a
  single instance at most, and the Gemini free tier's own rate limits.

## What it costs

| Part | Cost for a portfolio demo |
|---|---|
| Cloud Run | Free tier (180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests per month); scales to zero |
| Gemini API | Free tier, if the key comes from a project **without** billing |
| Artifact Registry, Cloud Build, Secret Manager | Usually free or a few cents per month |

Cloud Run needs a billing account even when usage stays in the free tier. Set a budget alert (step 2).

> **Privacy:** on the Gemini free tier, Google may use prompts and responses to improve its products. The chat
> page says so and asks visitors not to enter personal data. For a fully private setup, run LexAgent locally with Ollama.

## One-time setup (about 15 minutes)

### 1. Get a free Gemini API key

1. Open [Google AI Studio → API keys](https://aistudio.google.com/apikey) and sign in.
2. Click **Create API key**. Let it create a **new project** (or pick one that has **no billing account**).
3. Copy the key and keep it private. You paste it once, in step 3.

Keys from a project with billing are charged as the paid tier, so keep this project separate from the
Cloud Run project.

### 2. Create the Google Cloud project for Cloud Run

1. Open the [Google Cloud console](https://console.cloud.google.com), click the project picker at the top,
   then **New project**. Name it e.g. `lexagent-demo` and create it.
2. Link a billing account when asked (new Google Cloud customers get free trial credits).
3. Recommended: **Billing → Budgets & alerts → Create budget**, amount €5, alerts at 50%, 90% and 100%.

### 3. Deploy from Cloud Shell

1. In the console, make sure `lexagent-demo` is selected, then click the **Activate Cloud Shell** icon (`>_`, top right).
2. Run:

   ```bash
   gcloud config set project lexagent-demo        # your project ID, shown in the project picker
   git clone -b cloud-run-gemini https://github.com/rangamramesh/LexAgent.git
   cd LexAgent
   bash deploy/gcp/deploy.sh
   ```

3. Paste the Gemini key when asked (it isn't shown while you type), then press Enter.

The script enables the APIs, stores the key in Secret Manager, builds the image (about 5 minutes) and deploys.
It ends with the address of your demo: `https://lexagent-<id>.europe-west1.run.app`. Open it to use the chat page.

## Updating and removing

- **Update:** in Cloud Shell, `cd LexAgent && git pull && bash deploy/gcp/deploy.sh`.
- **Change the model:** `MODEL=gemini-3.6-flash bash deploy/gcp/deploy.sh` (any Gemini model ID your key can use).
- **Replace the key:** `NEW_KEY=1 bash deploy/gcp/deploy.sh`.
- **Remove everything:** delete the `lexagent-demo` project (IAM & Admin → Settings → Shut down), or run
  `gcloud run services delete lexagent --region europe-west1`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No Google Cloud project selected` | Run `gcloud config set project <your-project-id>` first. |
| Build fails with a permission error | Run the script again (new permissions can take a minute to apply). |
| Image build fails at `lexagent ingest` | EUR-Lex and CELLAR both failed; follow [`deploy/raw/README.md`](../deploy/raw/README.md). |
| Answers fail; logs show `403` from Gemini | The key is wrong or the free tier isn't available for its project; create a new key (step 1) and run with `NEW_KEY=1`. |
| Answers fail; logs show `429` from Gemini | Free-tier rate limit reached; wait a minute (LexAgent already retries), or pick another model. |
| Deploy refuses `--allow-unauthenticated` | Your organisation blocks public services; use a personal Google account. |

Logs: Cloud Run → `lexagent` → **Logs**.
