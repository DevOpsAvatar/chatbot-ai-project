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
1. Create a key at the Groq console (primary) and the Cerebras console (fallback). No card needed.
2. Check them. This prints the model names each key accepts:
```bash
read -rsp "Groq key: " GROQ_API_KEY; echo
read -rsp "Cerebras key (Enter to skip): " CEREBRAS_API_KEY; echo
export GROQ_API_KEY CEREBRAS_API_KEY
./scripts/check-llm.sh
```
If a default model name is wrong, set `GROQ_MODEL` or `CEREBRAS_MODEL` (or edit `app/llm.py`) before the build day. Free-tier limits come from third parties; confirm them on the consoles.

### A4. Run Ada on your machine
```bash
printf 'GROQ_API_KEY=%s\nCEREBRAS_API_KEY=%s\n' "$GROQ_API_KEY" "$CEREBRAS_API_KEY" > .env   # .env is git-ignored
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
read -rsp "Groq key: " G; echo; read -rsp "Cerebras key (optional): " C; echo
aws secretsmanager put-secret-value --secret-id chatbot/llm \
  --secret-string "{\"GROQ_API_KEY\":\"$G\",\"CEREBRAS_API_KEY\":\"$C\"}"; unset G C
```
Database passwords and session secrets are generated by Terraform; you never type them.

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
