#!/usr/bin/env bash
# Deploy the LexAgent demo to Google Cloud Run with Gemini as the LLM.
# Run it in Google Cloud Shell from the repository root:
#
#   bash deploy/gcp/deploy.sh
#
# It is safe to run again: every step reuses what already exists.
# Optional overrides (environment variables):
#   REGION=europe-west1  SERVICE=lexagent  MODEL=gemini-3.5-flash-lite  FAST_MODEL=<MODEL>
#   ALLOWED_ORIGIN=https://rangamramesh.github.io  DAILY_QUESTION_CAP=150  NEW_KEY=1 (replace the stored key)
set -euo pipefail

REGION="${REGION:-europe-west1}"
SERVICE="${SERVICE:-lexagent}"
MODEL="${MODEL:-gemini-3.5-flash-lite}"
FAST_MODEL="${FAST_MODEL:-$MODEL}"
ALLOWED_ORIGIN="${ALLOWED_ORIGIN:-https://rangamramesh.github.io}"
DAILY_QUESTION_CAP="${DAILY_QUESTION_CAP:-150}"
SECRET=gemini-api-key
REPO=lexagent

step() { printf '\n\033[1;36m▶ %s\033[0m\n' "$*"; }

PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
if [[ -z "$PROJECT" || "$PROJECT" == "(unset)" ]]; then
  echo "No Google Cloud project selected. Run: gcloud config set project <your-project-id>" >&2
  exit 1
fi
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"
RUNTIME_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/server:$(date +%Y%m%d-%H%M%S)"
echo "Project: $PROJECT  Region: $REGION  Service: $SERVICE  Model: $MODEL"

step "Enabling the APIs (first time only, takes a minute)"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com secretmanager.googleapis.com --quiet

step "Artifact Registry repository for the image"
gcloud artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 ||
  gcloud artifacts repositories create "$REPO" --repository-format docker --location "$REGION" \
    --description "LexAgent demo images" --quiet

step "Gemini API key in Secret Manager"
if ! gcloud secrets describe "$SECRET" >/dev/null 2>&1 || [[ "${NEW_KEY:-}" == "1" ]]; then
  echo "Paste your Gemini API key (from a Google Cloud project WITHOUT billing, so it stays on the free tier)."
  read -rsp "Gemini API key: " KEY; echo
  [[ -n "$KEY" ]] || { echo "No key entered." >&2; exit 1; }
  if gcloud secrets describe "$SECRET" >/dev/null 2>&1; then
    printf '%s' "$KEY" | gcloud secrets versions add "$SECRET" --data-file=- --quiet
  else
    printf '%s' "$KEY" | gcloud secrets create "$SECRET" --data-file=- --replication-policy automatic --quiet
  fi
  unset KEY
else
  echo "Using the key already stored (set NEW_KEY=1 to replace it)."
fi

step "Permissions for the build and the service"
gcloud secrets add-iam-policy-binding "$SECRET" --member "serviceAccount:${RUNTIME_SA}" \
  --role roles/secretmanager.secretAccessor --condition=None --quiet >/dev/null
for role in roles/artifactregistry.writer roles/logging.logWriter roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:${RUNTIME_SA}" \
    --role "$role" --condition=None --quiet >/dev/null
done

step "Building the image in Cloud Build (about 5 minutes: downloads the EU texts and builds the index)"
gcloud builds submit --config deploy/gcp/cloudbuild.yaml --substitutions "_IMAGE=${IMAGE}" --quiet .

step "Deploying to Cloud Run"
gcloud run deploy "$SERVICE" \
  --image "$IMAGE" --region "$REGION" \
  --allow-unauthenticated \
  --port 8080 --cpu 1 --memory 2Gi --cpu-boost \
  --min-instances 0 --max-instances 1 --concurrency 10 --timeout 300 \
  --set-env-vars "LLM_PROVIDER=gemini,LLM_MODEL=${MODEL},LLM_FAST_MODEL=${FAST_MODEL},LLM_MAX_TOKENS=1500,RATE_LIMIT_PER_MINUTE=5,DAILY_QUESTION_CAP=${DAILY_QUESTION_CAP},MAX_QUESTION_CHARS=500,CORS_ORIGINS=${ALLOWED_ORIGIN}" \
  --set-secrets "GEMINI_API_KEY=${SECRET}:latest" \
  --quiet

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format 'value(status.url)')"

step "Checking the service"
curl -sf --retry 5 --retry-delay 3 "${URL}/health"; echo

cat <<DONE

✅ LexAgent is live.
   Chat page: ${URL}
   API address for the portfolio page: ${URL}

Try a question:  curl -N -X POST ${URL}/ask/stream -H 'content-type: application/json' \\
                   -d '{"question": "Is a CV-screening tool high-risk under the AI Act?"}'
DONE
