# Deploy the LexAgent demo to AWS (Lambda + Bedrock)

```
 Chat page (GitHub Pages) ──HTTPS──▶ AWS Lambda (container, function URL, streaming) ──▶ Amazon Bedrock
                                      LangGraph agent · Qdrant + BM25 index · reranker        (LLM)
```

- **Lambda** runs the unchanged FastAPI app through the [Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter).
  The EUR-Lex index and the ONNX embedding and reranker models are built into the image, so nothing
  is downloaded at runtime.
- **Bedrock** provides the LLM via the Converse API. The function's IAM role grants access; no API key exists.
- **Streaming:** `POST /ask/stream` sends one Server-Sent Event per agent step, then the result.
- **Protection:** max 500 characters per question, a per-visitor rate limit, a hard daily question cap
  (atomic counter in DynamoDB) and an optional monthly AWS budget alert.

Everything is defined in [`deploy/aws/template.yaml`](../deploy/aws/template.yaml) (AWS SAM) and deployed
by the [`deploy-aws`](../.github/workflows/deploy-aws.yml) GitHub Actions workflow.

## What it costs

| Part | Cost for a portfolio demo |
|---|---|
| Lambda | Covered by the always-free tier (1M requests and 400,000 GB-seconds per month) |
| Bedrock (Claude Haiku 5.5) | Pay per token, roughly $0.003 per question |
| DynamoDB, ECR image storage, logs | Cents per month |

The daily cap (default 200 questions) bounds the worst case. Add your email as `BUDGET_EMAIL` to get an
alert at 80% of a $5 monthly budget.

## One-time setup (about 15 minutes)

All steps use the **Europe (Ireland) `eu-west-1`** region. Select it in the top-right of the AWS console.

### 1. Check model access in Bedrock

1. Open **Amazon Bedrock** in the console.
2. Open the model catalog, find **Claude Haiku 5.5** (Anthropic) and open it in the playground.
3. Ask it anything. If the console asks you to request or enable access, to accept the model's terms,
   or (first time using Anthropic models) to describe your use case, do that and wait until it's available.

The demo calls it through the `eu.anthropic.claude-haiku-5-5` cross-Region inference profile, which keeps
requests inside EU Regions. Any other Bedrock model works too: set the `ANSWER_MODEL` / `FAST_MODEL` variables.

### 2. Let GitHub deploy to your account (no AWS keys stored)

1. Open **CloudFormation** → **Create stack** → **With new resources**.
2. Choose **Upload a template file** and upload [`deploy/aws/github-deploy-role.yaml`](../deploy/aws/github-deploy-role.yaml).
3. Stack name: `lexagent-github-deploy`. Keep the defaults, except:
   set **CreateOidcProvider** to `false` if your account already has a GitHub identity provider
   (IAM → Identity providers → `token.actions.githubusercontent.com`).
4. Tick the IAM acknowledgement and create the stack.
5. When it's done, copy the **RoleArn** from the **Outputs** tab.

The role only works for workflows on the `aws-lambda-bedrock` branch of this repository, and its
IAM rights are limited to the demo stack's own roles.

### 3. Add the settings to GitHub

In this repository: **Settings** → **Secrets and variables** → **Actions**.

| Kind | Name | Value |
|---|---|---|
| Secret | `AWS_DEPLOY_ROLE_ARN` | the RoleArn from step 2 |
| Variable | `BUDGET_EMAIL` | your email, for the budget alert (optional) |
| Variable | `AWS_REGION` | `eu-west-1` (optional, this is the default) |
| Variable | `DAILY_QUESTION_CAP` | e.g. `200` (optional) |

### 4. Deploy

**Actions** → **deploy-aws** → **Run workflow** on branch `aws-lambda-bedrock`.

The run builds the image, deploys the stack, checks `/health` and asks one real question.
The API address is shown in the run summary (`https://<id>.lambda-url.eu-west-1.on.aws`).
Put it into `API_URL` in the chat page.

## Updating and removing

- **Update:** push to `aws-lambda-bedrock`, then run **deploy-aws** again.
- **Change the model:** set the `ANSWER_MODEL` / `FAST_MODEL` variables to other Bedrock model IDs and redeploy.
- **Remove everything:** delete the `lexagent-demo` stack in CloudFormation (and the
  `aws-sam-cli-managed-default` stack if nothing else uses it).

## Troubleshooting

| Symptom | Fix |
|---|---|
| Deploy fails with `Could not assume role` | Check the secret value and that the workflow ran on the `aws-lambda-bedrock` branch. |
| Answers fail, logs show `AccessDeniedException` for Bedrock | Model access isn't enabled (step 1), or the model ID isn't available from `eu-west-1`. |
| Image build fails at `lexagent ingest` | EUR-Lex blocked the download. Follow [`deploy/raw/README.md`](../deploy/raw/README.md). |
| Browser shows a CORS error | The page's address must match the `ALLOWED_ORIGIN` variable (default `https://rangamramesh.github.io`). |
| `429` errors | The per-minute or daily limit was reached; raise `DAILY_QUESTION_CAP` if needed. |
