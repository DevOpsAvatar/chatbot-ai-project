# Version 2: step-by-step setup, from clone to teardown

Do the steps in order. Each step says why it is there. Nothing in this guide has been run on AWS yet; when a step fails, note what failed in your build log and fix the repo, not just your shell.

Region `us-east-1`. Commands run from the repo root unless stated.

## Part A: Free, no AWS cost (about 1 hour)

### A1. Get the code
Fresh machine:
```bash
git clone https://github.com/DevOpsAvatar/chatbot-ai-project.git
cd chatbot-ai-project
git checkout v2-ada
```
Already have the repo at `~/Desktop/chatbot-ai-project` from version 1:
```bash
cd ~/Desktop/chatbot-ai-project
git status                     # must be clean; commit or stash first
git fetch origin
git checkout v2-ada
```
Stay on `v2-ada` for the whole build. Do not merge it yet (see B7 for why).

### A2. Tools
Check each one prints a version: `git`, `docker`, `aws` (v2), `terraform` (**1.11 or newer**, needed for `use_lockfile`), `kubectl`, `helm`, `jq`, `gh`, `k6`, `python3`.
```bash
terraform version
aws --version && kubectl version --client && helm version --short && k6 version
gh auth status                 # log in with: gh auth login
```

### A3. Free model keys
Ada tries providers in this order and uses the first one that has a key: Groq, Cerebras, Mistral, NVIDIA, OpenRouter. **You need only one working key.** If the Groq or Cerebras sites will not load, use any of the others (try another browser or network first, and turn off ad blockers).
1. Create a key at any of: Groq, Cerebras, Mistral (La Plateforme, phone verification), NVIDIA build.nvidia.com, OpenRouter. Free limits and model names change; the check below shows what your key accepts.
2. Check them. This prints the model names each key accepts:
```bash
read -rsp "Groq key: " GROQ_API_KEY; echo
read -rsp "Cerebras key (Enter to skip): " CEREBRAS_API_KEY; echo
read -rsp "Mistral key (Enter to skip): " MISTRAL_API_KEY; echo
read -rsp "NVIDIA key (Enter to skip): " NVIDIA_API_KEY; echo
read -rsp "OpenRouter key (Enter to skip): " OPENROUTER_API_KEY; echo
export GROQ_API_KEY CEREBRAS_API_KEY MISTRAL_API_KEY NVIDIA_API_KEY OPENROUTER_API_KEY
./scripts/check-llm.sh
```
If a default model name is wrong, set `GROQ_MODEL` or `CEREBRAS_MODEL` (or edit `app/llm.py`) before the build day. Free-tier limits come from third parties; confirm them on the consoles.

### A4. Run Ada on your machine
```bash
printf 'GROQ_API_KEY=%s\nCEREBRAS_API_KEY=%s\nMISTRAL_API_KEY=%s\nNVIDIA_API_KEY=%s\nOPENROUTER_API_KEY=%s\n' "$GROQ_API_KEY" "$CEREBRAS_API_KEY" "$MISTRAL_API_KEY" "$NVIDIA_API_KEY" "$OPENROUTER_API_KEY" > .env   # .env is git-ignored
docker compose up --build -d
curl localhost:8000/api/ready          # database, cache and llm should say ok
```
Open http://localhost:8000, sign up, chat, reload (history stays), sign out and in again.

### A5. Tests with real Postgres and Valkey
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r app/requirements-dev.txt
ruff check app
TEST_DB_HOST=localhost TEST_DB_PORT=5432 TEST_REDIS_HOST=localhost pytest   # check ports in docker-compose.yml
docker compose down
```
Expected: all pass, none skipped. If integration tests are skipped, the two `TEST_*` variables were not set.

### A6. Terraform sanity
```bash
terraform fmt -recursive terraform
terraform -chdir=terraform init -backend=false
terraform -chdir=terraform validate
```
Fix anything it reports and commit the fix on `v2-ada`. (This is the first time the v2 Terraform meets the real tool.)

### A7. Clean up leftovers from version 1
```bash
nano terraform/terraform.tfvars
```
- **Delete the `alb_dns_name = ...` line.** That ALB was destroyed. Leaving it makes CloudFront point at nothing.
- Keep `github_oidc_prefix` (the immutable subject for your repo) if it is there.
- Set `my_ip_cidr` to today's address: `curl -s https://checkip.amazonaws.com`, then add `/32`.

Check the GitHub side:
```bash
gh variable list               # AWS_ROLE_ARN and ECR_REPOSITORY are still from v1: you will overwrite them in B6
gh secret list                 # SONAR_TOKEN, SLACK_WEBHOOK_URL should exist
```
Make sure the environments `development`, `staging`, `production` exist (production with you as required reviewer).

### A8. Preflight
```bash
aws sts get-caller-identity    # your IAM user, not root
./scripts/preflight.sh         # clock, DNS, IP, identity: all OK before you continue
```
Use a stable network. Billing starts in Part B.

## Part B: Build on AWS (billing runs)

### B1. Terraform state bucket
```bash
./scripts/bootstrap-state.sh   # creates the versioned, encrypted bucket, writes terraform/backend.hcl
terraform -chdir=terraform init -backend-config=backend.hcl -reconfigure
```
`-reconfigure` matters: version 1 used a DynamoDB lock table and v2 uses S3 native locking.

### B2. Infrastructure (about 25 to 40 min)
```bash
terraform -chdir=terraform plan -out=tfplan      # read it: VPC, EKS, RDS prod, RDS staging, two caches, ECR, secrets, edge
terraform -chdir=terraform apply tfplan
```
Open the SNS email and click **Confirm subscription**. Commit the lock file if it changed: `git add terraform/.terraform.lock.hcl && git commit`.

### B3. Secrets you type yourself
Alerts:
```bash
read -rsp "Slack webhook: " HOOK; echo; read -rsp "Gmail app password: " APP; echo
aws secretsmanager put-secret-value --secret-id chatbot/alerting \
  --secret-string "{\"slack_webhook\":\"$HOOK\",\"gmail_app_password\":\"$APP\"}"
unset HOOK APP
```
Model keys (one shared secret for all environments). **Do this before the first deploy**, or the staging and production smoke checks fail on purpose:
```bash
# Re-uses the variables you exported in A3. If this is a new shell, run the A3 read lines again first.
aws secretsmanager put-secret-value --secret-id chatbot/llm --secret-string "$(jq -n \
  --arg g "${GROQ_API_KEY:-}" --arg c "${CEREBRAS_API_KEY:-}" --arg m "${MISTRAL_API_KEY:-}" \
  --arg n "${NVIDIA_API_KEY:-}" --arg o "${OPENROUTER_API_KEY:-}" \
  '{GROQ_API_KEY:$g,CEREBRAS_API_KEY:$c,MISTRAL_API_KEY:$m,NVIDIA_API_KEY:$n,OPENROUTER_API_KEY:$o}')"
unset GROQ_API_KEY CEREBRAS_API_KEY MISTRAL_API_KEY NVIDIA_API_KEY OPENROUTER_API_KEY
```
Database passwords and session secrets are generated by Terraform; you never type them.

**How the keys stay secure:** `.env` exists only on your laptop for local runs and is git-ignored (and the secret scan blocks commits containing keys). On AWS the keys live only in Secrets Manager (`chatbot/llm`, encrypted with KMS). External Secrets copies them into a Kubernetes Secret in each app namespace using a read-only IAM role (Pod Identity), and the app reads them from environment variables. They are never in Git, Terraform code, container images or CI logs, and the API responses never return them. Rotation is drill 3. Limits: anyone with `kubectl get secret` rights in the namespace can read them (the viewer role is denied), and the free provider sees your prompts, so tell users not to enter sensitive data.

### B4. Connect kubectl and install platform tools (about 15 to 25 min)
```bash
aws eks update-kubeconfig --name chatbot-ai
kubectl get nodes -L topology.kubernetes.io/zone     # 2 nodes, 2 zones
./scripts/bootstrap.sh       # LB controller, External Secrets, monitoring, autoscaler, Kyverno + policy, ArgoCD
kubectl get pods -A
kubectl -n kyverno get pods                           # admission pods Running
kubectl get clusterpolicy verify-signed-images
kubectl -n kube-system get deploy | grep -i autoscaler
kubectl -n monitoring get externalsecret
```
**Known risk:** the Kyverno flag that lets it read ECR signatures (`--registryCredentialHelpers=default,amazon`) and the chart values were not verified against the real chart. If app pods are later refused with a signature error that is *not* an "unsigned image" error, switch the policy to audit while you fix it:
```bash
kubectl patch clusterpolicy verify-signed-images --type merge -p '{"spec":{"validationFailureAction":"Audit"}}'
```
Record that you did, and switch back to `Enforce` before drill 5.

### B5. Point GitHub at the new AWS account resources
```bash
gh variable set AWS_ROLE_ARN   --body "$(terraform -chdir=terraform output -raw ci_role_arn)"
gh variable set ECR_REPOSITORY --body "$(terraform -chdir=terraform output -raw ecr_repository_url)"
```
Check the CloudFront prefix list id is still the one in `k8s/overlays/prod/ingress.yaml`:
```bash
aws ec2 describe-managed-prefix-lists --region us-east-1 \
  --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
  --query 'PrefixLists[0].PrefixListId' --output text
```

### B6. First pipeline run, from the v2 branch
The workflow only builds and deploys from `main`, so the first run needs the code on `main`. Do this now, not before B5:
```bash
gh pr create --base main --head v2-ada --title "Version 2: Ada" --body "See docs/09 and docs/10"
gh pr checks --watch           # secrets-scan, test, iac-scan must pass
gh pr merge --squash --delete-branch=false
gh run watch                   # build, scan, sign, push, then dev and staging render to the deploy branch
```
Why not earlier: merging before B5 would start `build-and-release` with the old v1 role and fail. Why this order is safe: the cluster, ECR and secrets already exist when it runs.

`deploy-prod` now waits for approval. **Do not approve yet.**

### B7. ArgoCD apps and staging checks
Only now, because the `deploy` branch had stale version 1 manifests until this run:
```bash
git fetch origin && git ls-remote --heads origin deploy
kubectl apply -f gitops/argocd.yaml
kubectl -n argocd get applications
```
Wait for dev and staging to become Synced and Healthy. Migration (PreSync) and smoke (PostSync) Jobs run in each:
```bash
kubectl -n chatbot-staging get jobs
kubectl -n chatbot-staging logs job/$(kubectl -n chatbot-staging get jobs -o name | grep smoke | head -1 | cut -d/ -f2)
kubectl -n chatbot-dev get pods,externalsecret
kubectl -n chatbot-staging port-forward svc/chatbot 8082:80      # open http://localhost:8082, sign up, chat
```
ArgoCD password:
```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
kubectl -n argocd port-forward svc/argocd-server 8080:443        # https://localhost:8080, user admin
```
Never screenshot the password.

### B8. Approve production
GitHub > Actions > the run > **Review deployments** > approve `production`. Then:
```bash
kubectl -n argocd get applications
kubectl -n chatbot-prod get pods,ingress,hpa,externalsecret
kubectl -n chatbot-prod get ingress chatbot -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'; echo   # ALB takes a few minutes
```
The CI production gate warns and skips the check on this first deploy because `PROD_URL` is not set yet. That is intended (so a first deploy is not rolled back). It is armed in B9.

### B9. CloudFront, WAF and the production gate
```bash
ALB=$(kubectl -n chatbot-prod get ingress chatbot -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
echo "alb_dns_name = \"$ALB\"" >> terraform/terraform.tfvars
terraform -chdir=terraform apply                 # CloudFront takes several minutes
URL=$(terraform -chdir=terraform output -raw cloudfront_url); echo "$URL"
curl "$URL/api/ready"                            # status ok
curl -m 5 "http://$ALB/health"                   # should time out: only CloudFront may reach the ALB
curl -i "$URL/api/chat?q=<script>alert(1)</script>"   # WAF 403
gh variable set PROD_URL --body "$URL"
```
Open `$URL` in a browser: sign up and chat with Ada. Test the gate by hand:
```bash
./scripts/verify-deploy.sh "$URL"
```
Optional ZAP scan: `gh workflow run dast -f url=$URL` (only your own site).

### B10. Enforce the secret scan with branch protection
```bash
./scripts/protect-branches.sh
```
From now on nobody can push to `main` directly, including you. Work on a branch and open a PR.

### B11. Viewer access check (RBAC)
```bash
ROLE=$(terraform -chdir=terraform output -raw developer_role_arn)
aws eks update-kubeconfig --name chatbot-ai --role-arn "$ROLE" --alias viewer --user-alias viewer
kubectl --context viewer -n chatbot-prod get pods                   # allowed
kubectl --context viewer -n chatbot-prod get secrets                # Forbidden
kubectl --context viewer -n chatbot-prod auth can-i delete pods     # no
aws eks update-kubeconfig --name chatbot-ai                         # back to admin
```
You now have the "working system". Take the baseline screenshots (see `docs/screenshots`), blurring account ids, your IP, emails and webhooks.

## Part C: Drills
Go to [docs/09-v2-build-day.md](09-v2-build-day.md) and run drills 1 to 9. Each has pre-stated pass criteria and screenshot names. Order that works well: 8 (logs), 7 (database), 5 (unsigned image), 4 (bad release), 3 (leaked key), 2 (alarms), 6 (autoscaling), 1 (zone and database failover), 9 (Ada). Record failures honestly; a failed drill with a fix is better evidence than a clean pass.

Load test note: the WAF blocks one IP above 2000 requests per 5 minutes. `load-test/load.js` is sized (4 virtual users, about 4 requests a second) to stay under it:
```bash
k6 run -e BASE_URL="$URL" load-test/load.js
```

## Part D: The Ada recording (15 to 30 seconds)
Sign up on the CloudFront URL, ask Ada something, then a follow-up that only makes sense with the first answer ("what did I just ask?"). The receipt line under the reply shows the provider and model. Keep the receipt visible; blur nothing except your email.

## Part E: Teardown (stops billing)
Save every screenshot first, then:
```bash
./scripts/teardown.sh | tee teardown.log
terraform -chdir=terraform state list      # must be empty
./scripts/destroy-state.sh
./scripts/verify-clean.sh
```
Check Billing next day and again after about 48 hours. Fill the `[AMOUNT]` placeholder in `docs/07-linkedin-post.md` only with the settled figure.

## If something goes wrong
| Symptom | Fix |
|---|---|
| `terraform init` complains about the backend | you skipped `-reconfigure`, or `backend.hcl` is missing: re-run `bootstrap-state.sh` |
| CI `build-and-release` fails on credentials | `AWS_ROLE_ARN` still holds the version 1 value: redo B5 |
| ArgoCD apps `Unknown` | the `deploy` branch has not been written yet: finish a pipeline run first |
| App pods refused by Kyverno with a registry or signature-read error | see the Audit fallback in B4 |
| Smoke Job fails on "live model required" | `chatbot/llm` is empty or the model name is wrong: run `check-llm.sh`, fix the secret, re-sync |
| Migration Job fails | `kubectl -n <ns> logs job/<migrate job>`; usually the DB is not yet reachable or the migrate secret has not synced |
| `kubectl` times out | your IP changed: update `my_ip_cidr`, `terraform apply` |
| Prod gate rolled back a release | it found the new version unhealthy: read the run log, fix, and ship a new commit |
| Cluster Autoscaler not found | the deployment name differs by chart version: `kubectl -n kube-system get deploy` |
| Other | the troubleshooting table in [01-setup-guide.md](01-setup-guide.md) |

## Evidence: what to screenshot, when, and how to push it

### Rules
- Save each file at `docs/screenshots/<folder>/<name>.png` as you go, with the exact names below. Include the browser or terminal title bar and a visible clock where possible.
- **Blur before saving:** AWS account ID, your IP, email, Slack webhook, ArgoCD or Grafana passwords, API keys, the `node ...` label under replies (it holds part of a private IP).
- Capture at the moment it happens. Anything you did not capture is listed as "not captured" in the docs, not recreated.

### Where each screenshot is taken
| When (guide step) | Screenshot | What it must show |
|---|---|---|
| A3 | `00-prep/03-tool-versions.png` | the version commands from A2 (terraform 1.11+) |
| A4 | `01-local/02-chat-ui.png` | Ada signed in, with a contextual reply and the receipt line |
| A5 | `01-local/03-tests-pass.png` | pytest: all passed, none skipped |
| A5 | `01-local/01-compose-up.png` | `docker compose ps` with app, db, redis |
| B1 | `03-terraform/00-state-bootstrap.png` | output of `bootstrap-state.sh` (blur account ID) |
| B2 | `03-terraform/00-plan.png`, `01-apply-complete.png` | plan summary and "Apply complete" |
| B2 | `03-terraform/02-vpc-resource-map.png`, `04-eks-active.png`, `06-rds-multi-az.png`, `07-secrets-names.png` | AWS console: VPC resource map, EKS Active, prod RDS Multi-AZ, secret names only |
| B2 | `17-staging-data/00-staging-rds-valkey.png` | console: the small staging RDS and Valkey |
| B4 | `04-platform/01-nodes-two-azs.png`, `02-pods-running.png`, `03-helm-list.png` | nodes in two zones, all pods Running, helm list |
| B4 | `15-kyverno/03-policy.png` | `kubectl get clusterpolicy verify-signed-images -o yaml` |
| B6 | `02-github/05-environments.png`, `05-pipeline-gitops/01-pipeline-green.png`, `02-ecr-image.png` | environments list, green run (waiting at production), image in ECR |
| B7 | `05-pipeline-gitops/03-argocd-synced.png`, `04-pods.png` | ArgoCD dev and staging Synced and Healthy, pods |
| B7 | `17-staging-data/00-smoke-job.png` | smoke Job log showing it passed |
| B8 | `05-pipeline-gitops/07-prod-approval.png`, `06-dev-staging-and-prod.png` | approval screen, then all three apps healthy |
| B9 | `06-edge/01-chat-via-cloudfront.png`, `02-alb-blocked.png`, `03-waf-403.png`, `04-target-group-healthy.png` | chat on the CloudFront URL, ALB curl timing out, WAF 403, healthy target group |
| B9 | `05-pipeline-gitops/08-verify-deploy.png` | `verify-deploy.sh` passing |
| B10 | `11-test4-leak/07-branch-protection.png` | the branch rule listing the three required checks |
| B11 | `05-pipeline-gitops/05-rbac-forbidden.png` | the Forbidden and `no` results |
| Part C | the 📸 lines under each drill in `docs/09-v2-build-day.md` | folders `09-test2-az` ... `12-test5-k8s`, `15-kyverno`, `16-autoscaling`, `17-staging-data`, `07-observability/04-log-delivery.png` |
| Part D | `18-ada/01-signup.png`, `02-context-reply.png`, `03-network-response.png`, `04-second-user-isolated.png` and the 15 to 30 s recording (`18-ada/ada-demo.mp4` or a GIF) | sign-up, a follow-up answered from context, browser network tab showing the real API call, a second user not seeing the first user's history |
| Observability, any time after B9 | `07-observability/01-grafana.png`, `02-prometheus-targets.png`, `06-slack-pipeline-alerts.png` | Grafana panels, targets up, Slack message |
| E, before teardown | `13-cost/01-cost-explorer.png`, `03-credits.png` | cost by service, credit balance |
| E, after teardown | `14-teardown/01-destroy-complete.png`, `02-verify-clean.png` | `terraform destroy` complete, `verify-clean.sh` output empty |
| Next day and +48 h | `13-cost/02-final-bill.png` | the settled bill, then fill `[AMOUNT]` |

### How to push the evidence
Branch protection (B10) blocks direct pushes to `main`, so evidence goes on a branch and through a pull request. Do it in batches (after B11, after drills, after teardown) so nothing is lost if the session or laptop dies.

First batch, once only:
```bash
git checkout main && git pull
git checkout -b evidence-v2
```
Every batch:
```bash
git status                                  # only docs/screenshots and docs text should be listed
pre-commit run --all-files                  # secret scan; fix anything it finds before continuing
git add docs/screenshots docs
git commit -m "docs: v2 evidence, <what this batch covers>"
git push -u origin evidence-v2
gh pr create --base main --head evidence-v2 --title "v2 evidence: <batch>" --body "Screenshots and notes"
gh pr checks --watch
gh pr merge --squash --delete-branch=false
git checkout main && git pull && git checkout evidence-v2 && git merge main
```
Check each image after pushing: open it on GitHub and confirm nothing sensitive is visible. If one is, blur it, replace the file and push again; a leaked key also needs rotating (drill 3 shows how).

Do **not** use `git add -A` on the build day: it can stage `terraform.tfvars`, `backend.hcl` and `.env`. They are git-ignored, but the explicit paths above are the safer habit.

### What to update in the docs after the day
For each drill, write the result in `docs/09-v2-build-day.md` against its pre-stated pass criteria: pass, fail, or not captured. Update `README.md` status and `docs/05-cost.md` with the real numbers. Then update the LinkedIn post. Commit these in the final batch after teardown.
