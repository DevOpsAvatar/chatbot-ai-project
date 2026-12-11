# Setup guide

Region: `us-east-1`. Commands assume Ubuntu and are run from the repo root.

| Stage | What | Time | Billing |
|---|---|---|---|
| 0-2 | Accounts, tools, local run, GitHub | 60-90 min | free |
| 3-7 | Build on AWS (three environments) | about 2.5-3 h | **running** |
| Tests | 5 break/fix tests | about 90 min | **running** |
| Teardown | [06-teardown.md](06-teardown.md) | 30 min | stops |

Finish stages 0-2 before creating anything on AWS. The billed window is then about 5 hours if nothing goes wrong; allow extra on a first attempt.

**Screenshots:** save as `docs/screenshots/<stage-folder>/NN-short-name.png`. Before committing, blur account IDs, your IP, email, webhook URLs and passwords.

## Stage 0: Accounts and tools
**Why:** most lost time is a missing tool or permission found mid-build, while the meter runs.

1. AWS: enable MFA on root. Create an IAM admin user (or Identity Center user) with MFA and work as that user. Root cannot assume the developer role used later.
2. Billing console > Credits: note your balance, expiry and plan type. On the **Free plan**, some services or sizes are restricted. If an apply is refused, see Troubleshooting. Do not join AWS Organizations: it ends Free Tier credits.
3. Install from the official docs: `git`, `docker`, AWS CLI v2, `terraform` (1.9+), `kubectl`, `helm`, `k6`, `gh`.
4. `aws configure`, then `aws sts get-caller-identity`.
5. Create a Slack workspace with a `#alerts` channel and an Incoming Webhook.
6. Gmail: turn on 2-Step Verification and create an App Password for Alertmanager.
7. SonarQube Cloud: sign in with GitHub, create the organization and project (free for public repos), turn off Automatic Analysis, create a token.

📸 not captured: `00-prep/01-mfa.png`, `02-credit-balance.png`, `03-tool-versions.png`. The credit balance is shown in `13-cost/03-credits.png`.

## Stage 1: Run the app locally
**Why:** prove the app works before adding cloud variables.

```bash
docker compose up --build -d
curl localhost:8000/health
curl -X POST localhost:8000/api/chat -H 'Content-Type: application/json' -d '{"message":"hello"}'
python3 -m venv .venv && . .venv/bin/activate
pip install -r app/requirements-dev.txt
ruff check app && pytest && pip-audit -r app/requirements.txt
docker compose down
```
Run the POST twice: the second reply shows `"cached": true`.

📸 `01-local/01-compose-up.png`, `02-chat-ui.png`, `03-tests-pass.png`

## Stage 2: GitHub repository
1. Replace the placeholders:
```bash
GH_USER=your-github-username
sed -i "s/YOUR_GITHUB_USERNAME/$GH_USER/g" gitops/argocd.yaml .github/CODEOWNERS
nano sonar-project.properties          # organization and project key
nano platform/monitoring-values.yaml   # your Gmail, 3 places
```
Your email will be public in the repo. Use a separate alerts address if you prefer.

2. Local secret hook, then push:
```bash
sudo apt install -y pre-commit && git init -b main && pre-commit install
git add . && git commit -m "feat: initial chatbot platform"
gh repo create chatbot-ai-project --public --source=. --push
gh secret set SONAR_TOKEN
gh secret set SLACK_WEBHOOK_URL
```
3. Settings > Code security: enable Dependabot alerts, secret scanning and push protection.
4. Supply-chain hardening: pin every action to a commit SHA with [pinact](https://github.com/suzuki-shunsuke/pinact) (`pinact run`), review the diff, commit. Tags can be moved; the March 2026 Trivy incident did exactly that.
5. Check the first run: scans and tests pass; `build-and-release` is skipped because AWS is not connected yet.

6. Create the three environments: repo Settings > Environments > New environment: `development`, `staging`, `production`. On `production` only, tick **Required reviewers**, add yourself, leave "Prevent self-review" off, and Save. Without this, production deploys with no approval.

Branch protection: for a solo lab, block force pushes and deletion on `main`. In a team also require a pull request, a code owner review and passing checks.

📸 `02-github/01-repo.png`, `02-first-run.png`, `03-sonarqube.png`, `04-security-settings.png`, `05-environments.png`, `06-dependabot-prs.png`

## Stage 3: Infrastructure with Terraform (billing starts)

### Step 0: bootstrap remote state
Terraform keeps a state file recording what it built. We store it in S3 (versioned, encrypted, private) with native S3 locking so two runs can't write it at once. Terraform can't create its own state bucket, so a script does it first. It costs a few cents at most.
```bash
./scripts/bootstrap-state.sh          # safe to re-run
```
It prints the bucket name and writes `terraform/backend.hcl` (git-ignored; it holds your account ID, which is why the bucket name isn't in `backend.tf`). Run `init` after this step, never before. If you already ran `terraform init` or `plan` without it, there may be a local `terraform.tfstate`: use `-migrate-state` below to move it into S3.

```bash
terraform -chdir=terraform init -backend-config=backend.hcl            # new setup
terraform -chdir=terraform init -backend-config=backend.hcl -migrate-state   # had local state; answer yes
```
Terraform 1.11 or newer is required for native S3 locking (`use_lockfile`).

📸 not captured: `03-terraform/00-state-bootstrap.png`. See `00-plan.png` and `0.5-rehearsal-apply.png` for the first plan and the rehearsal apply.

### Steps
```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
curl -s https://checkip.amazonaws.com     # put this /32 in my_ip_cidr
nano terraform/terraform.tfvars
terraform -chdir=terraform init -backend-config=backend.hcl   # skip if you already did this in step 0
terraform -chdir=terraform validate
terraform -chdir=terraform plan -out=tfplan    # read it
terraform -chdir=terraform apply tfplan        # about 20-30 min
```
Click **Confirm subscription** in the AWS SNS email.

Commit the provider lock file: `git add terraform/.terraform.lock.hcl`.

Set the alerting secret (typed, so it stays out of shell history):
```bash
read -rsp "Slack webhook: " HOOK; echo; read -rsp "Gmail app password: " APP; echo
aws secretsmanager put-secret-value --secret-id chatbot/alerting \
  --secret-string "{\"slack_webhook\":\"$HOOK\",\"gmail_app_password\":\"$APP\"}"
unset HOOK APP
```
Model keys for Ada (free tiers; one shared secret for all environments). Check them first with `scripts/check-llm.sh`:
```bash
read -rsp "Groq key: " G; echo; read -rsp "Cerebras key (optional): " C; echo
aws secretsmanager put-secret-value --secret-id chatbot/llm \
  --secret-string "{\"GROQ_API_KEY\":\"$G\",\"CEREBRAS_API_KEY\":\"$C\"}"; unset G C
```
With no key the app runs in labelled demo mode, and the staging and production smoke checks fail on purpose so a missing key is noticed. Version 2 details: [docs/09-v2-build-day.md](09-v2-build-day.md).

📸 `03-terraform/01-apply-complete.png`, `02-vpc-resource-map.png`, `03-nacls.png`, `04-eks-active.png`, `05-nodes.png`, `06-rds-multi-az.png`, `07-secrets-names.png` (names only), `08-ecr.png`, `09-valkey.png`, `10-sns-confirmed.jpeg`

## Stage 4: Platform tools
```bash
./scripts/bootstrap.sh          # LB controller, External Secrets, monitoring, ArgoCD
kubectl get nodes -L topology.kubernetes.io/zone
kubectl get pods -A
kubectl -n monitoring get externalsecret
```
Record the chart versions printed by `helm list -A`, including the monitoring chart (not pinned on first install).

📸 `04-platform/01-nodes-two-azs.png`, `02-pods-running.png`, `03-helm-list.png`

## Stage 5: Pipeline and GitOps
```bash
gh variable set AWS_ROLE_ARN --body "$(terraform -chdir=terraform output -raw ci_role_arn)"
gh variable set ECR_REPOSITORY --body "$(terraform -chdir=terraform output -raw ecr_repository_url)"
gh workflow run ci-cd && gh run watch
```
This builds, scans, signs, pushes to ECR, then writes dev and staging to the `deploy` branch. The `deploy-prod` job waits: do not approve it yet (`gh run watch` will keep waiting; Ctrl+C is safe). Then check the CloudFront prefix list ID and compare it with `k8s/overlays/prod/ingress.yaml`:
```bash
aws ec2 describe-managed-prefix-lists --region us-east-1 \
  --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing \
  --query 'PrefixLists[0].PrefixListId' --output text
```
(If different, edit `k8s/overlays/prod/ingress.yaml`, push, and use the new run below.)

```bash
kubectl apply -f gitops/argocd.yaml           # prod shows an error until it is promoted: expected
kubectl -n chatbot-dev get pods,externalsecret
kubectl -n chatbot-dev port-forward svc/chatbot 8081:80      # http://localhost:8081, then Ctrl+C
kubectl -n chatbot-staging port-forward svc/chatbot 8082:80  # check staging the same way
# Staging good? In GitHub > Actions > the run > Review deployments > approve production.
kubectl -n chatbot-prod get pods,ingress,hpa,externalsecret
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
kubectl -n argocd port-forward svc/argocd-server 8080:443   # https://localhost:8080, user admin
```
Change the admin password. Never screenshot it.

Prove RBAC:
```bash
ROLE=$(terraform -chdir=terraform output -raw developer_role_arn)
aws eks update-kubeconfig --name chatbot-ai --role-arn "$ROLE" --alias viewer --user-alias viewer
kubectl --context viewer -n chatbot-prod get pods                      # allowed
kubectl --context viewer -n chatbot-prod get secrets                   # Forbidden
kubectl --context viewer -n chatbot-prod auth can-i delete pods        # no
kubectl --context viewer -n chatbot-dev  auth can-i delete pods        # yes
aws eks update-kubeconfig --name chatbot-ai                            # back to admin
```

Reject, do not leave waiting, any older production approvals: approving an old run deploys that old version.

📸 `05-pipeline-gitops/01-pipeline-green.png`, `02-ecr-image.png`, `03-argocd-synced.png`, `04-pods.png`, `05-rbac-forbidden.png`, `06-dev-staging-and-prod.png`, `07-prod-approval.png`

Notes on the captures: `03-argocd-synced.png` was taken during the production incident, so `chatbot-dev` shows **Degraded**; `06-dev-staging-and-prod.png` is the healthy end state (three apps Synced and Healthy, two prod pods Running). `05-rbac-forbidden.png` shows the `kubectl auth can-i` answers (dev yes, prod no); its last block is a command error, not a Forbidden message. `07-prod-approval.png` shows the pipeline run page, not the approval dialog.

## Stage 6: CDN, WAF and failover page
```bash
ALB=$(kubectl -n chatbot-prod get ingress chatbot -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
echo "alb_dns_name = \"$ALB\"" >> terraform/terraform.tfvars
terraform -chdir=terraform apply
URL=$(terraform -chdir=terraform output -raw cloudfront_url); echo $URL
curl $URL/health
curl -m 5 http://$ALB/health                  # should time out: only CloudFront is allowed
curl -i "$URL/api/chat?q=<script>alert(1)</script>"   # WAF returns 403
gh workflow run dast -f url=$URL              # OWASP ZAP baseline; only scan your own site
```
After changing the UI later, clear the CDN cache once the new version is deployed (use your distribution ID):
```bash
aws cloudfront create-invalidation --distribution-id <ID> --paths '/*'
```
The small `node ...` label under each reply is handy evidence in the zone test. It contains part of a private IP, so blur it in public screenshots.

📸 `06-edge/01-chat-via-cloudfront.png`, `02-alb-blocked.png`, `03-waf-403.png`, `04-target-group-healthy.png`. Not captured: `05-zap-report.png` (the ZAP scan was not run).

## Stage 7: Observability and autoscaling
```bash
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-prometheus 9090
```
In Grafana, add panels:
- `sum by (status) (rate(chatbot_requests_total[1m]))`
- `histogram_quantile(0.95, sum by (le) (rate(chatbot_request_seconds_bucket[5m])))`

Logs: CloudWatch > Log groups > `/aws/containerinsights/chatbot-ai/application`.

Load test while watching the HPA:
```bash
k6 run -e BASE_URL=$URL load-test/load.js
kubectl -n chatbot-prod get hpa -w
```
One IP above the WAF rate limit (2000 requests per 5 minutes) gets blocked. For the load test, raise `limit` in `terraform/edge.tf` to 20000 and apply, then restore it. A mock app is light, so the HPA may not scale; report what you see.

📸 `07-observability/01-grafana.png`, `02-prometheus-targets.png`, `03-pod-logs-kubectl.png` (application logs read with `kubectl logs`, not the CloudWatch console), `06-slack-pipeline-alerts.png`, `07-gmail-alert-firing.png`, `08-gmail-alert-resolved.png`. Not captured: the k6 results and the HPA scaling (`04-k6-results.png`, `05-hpa.png`).

Next: [break/fix tests](02-break-fix-tests.md).

## Troubleshooting
| Symptom | Check |
|---|---|
| Free plan rejects an instance type | `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true`; set `node_instance_type`. `c7i-flex.large` is the next choice |
| RDS Multi-AZ or backup rejected | set `db_multi_az = false` (record that you lost DB failover) or upgrade the plan |
| GitHub OIDC provider already exists | `terraform import aws_iam_openid_connect_provider.github <arn>` |
| GuardDuty `SubscriptionRequiredException` | Free plan blocks it. `enable_guardduty = false` is now the default; threat detection uses audit-log alarms |
| `no such host` / `i/o timeout` on a hotspot | run `scripts/preflight.sh` (DNS, IP, clock, identity); if your IP changed, update `my_ip_cidr` and apply |
| Ingress has no address | `kubectl -n kube-system logs deploy/aws-load-balancer-controller`; if AccessDenied, attach the IAM policy published for your controller version |
| `chatbot-env` secret missing | `kubectl -n <namespace> describe externalsecret chatbot-env` |
| `ImagePullBackOff` | did the pipeline push the tag shown in `rendered/<env>/all.yaml` on the `deploy` branch? |
| `kubectl` times out | your public IP changed: update `my_ip_cidr` and apply |
| Image scan fails | rebuild on a newer base or upgrade the package; do not just disable the gate |
| `Not authorized to perform sts:AssumeRoleWithWebIdentity` in the pipeline | the repo sends an immutable OIDC subject. `gh api repos/OWNER/REPO/actions/oidc/customization/sub`, then set `github_oidc_prefix` in `terraform.tfvars` |
| `Every policy statement must have a unique ID` | give each SNS policy statement a `Sid` (fixed in the repo) |
| Pods rejected with a Pod Security error mentioning an OpenTelemetry sidecar | set the `instrumentation.opentelemetry.io/inject-*: "false"` annotations on the deployment (fixed in the overlays) |
| `no such host` during apply | network DNS dropped; run `scripts/preflight.sh`, fix DNS, re-run `terraform apply` (it resumes) |
| Pipeline ran but nothing deployed, ArgoCD apps `Unknown` | the `deploy` branch does not exist until a pipeline run passes the deploy jobs |
| Scanner test did not fail | do not use AWS's documentation example keys; they are ignored by Gitleaks |
