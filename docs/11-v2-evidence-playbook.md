# Version 2 evidence playbook: every command, every screenshot, every push

Use this next to [10-v2-step-by-step.md](10-v2-step-by-step.md) (the build) and [09-v2-build-day.md](09-v2-build-day.md) (the drill criteria). This file puts them in one running order. Work top to bottom. Each **checkpoint** ends with a push.

## Rules for every screenshot
- Save to `docs/screenshots/<folder>/<name>.png` with the exact name given.
- Show the terminal or browser title bar and a clock if you can.
- **Blur** before saving: AWS account ID, your IP, email, Slack webhook, ArgoCD/Grafana passwords, API keys, the `node ...` label under Ada's replies.
- Take it **when it happens**. If you missed it, do not recreate it: write "not captured" in the report.
- Terminal tip: `export PS1='\u@\h:\w\$ '` keeps prompts clean. Use `date -u` in the command if there is no clock.

## How the pushing works
Run this after each checkpoint (it only ever commits files under `docs/`, asks you to confirm you blurred the images, and pushes to the branch `evidence-v2`):
```bash
./scripts/push-evidence.sh "checkpoint 3: terraform applied"
```
The first run creates `evidence-v2` from whatever branch you are on. Create it from `main` after the first PR merge (B6 in the guide) so it contains the latest code:
```bash
git switch main && git pull && git switch -c evidence-v2     # once
```
Before B6 the code is still on `v2-ada`; start `evidence-v2` from `v2-ada` instead, and merge `main` into it later.

Evidence reaches `main` through one pull request at the end of each Part (it is not needed for the evidence to be safe):
```bash
gh pr create --base main --head evidence-v2 --title "v2 evidence: <part>" --body "Screenshots and notes"
gh pr checks --watch && gh pr merge --squash --delete-branch=false
git switch main && git pull && git switch evidence-v2 && git merge main
```
After branch protection (B10), these are the only way into `main`. Never use `git add -A` on build day.

## Notes file: write as you go
Keep `docs/reports/v2-notes.md` open. For every step add a line: time (UTC), what you did, result, and any surprise. You write the drill reports from this and from the screenshots.
```bash
date -u +"%F %T UTC" >> docs/reports/v2-notes.md; echo "B2: terraform apply started" >> docs/reports/v2-notes.md
```

---

## PART 1. Free preparation (no AWS cost)

### CP1: tools and local run
```bash
terraform version && aws --version && kubectl version --client && helm version --short && k6 version && gh --version | head -1 && docker --version
```
📸 **now** → `00-prep/03-tool-versions.png` (terraform must say 1.11 or newer).

```bash
docker compose up --build -d
docker compose ps
```
📸 `01-local/01-compose-up.png` (app, db, redis all Up).

Open http://localhost:8000. Sign up, ask Ada something, ask a follow-up that needs the first answer.
📸 `01-local/02-chat-ui.png` (signed in, contextual reply, receipt line with provider and model; blur email).

Run the tests (see the guide A5 for the `TEST_*` variables):
```bash
ruff check app && TEST_DB_HOST=localhost TEST_REDIS_HOST=localhost pytest -q
```
📸 `01-local/03-tests-pass.png` (all passed, no "skipped").
```bash
docker compose down
./scripts/push-evidence.sh "checkpoint 1: local run and tests"
```

---

## PART 2. Build on AWS (billing runs; keep a note of the start time)

### CP2: state and Terraform
```bash
./scripts/preflight.sh
./scripts/bootstrap-state.sh
terraform -chdir=terraform init -backend-config=backend.hcl -reconfigure
```
📸 `03-terraform/00-state-bootstrap.png` (output of `bootstrap-state.sh`; blur account ID).
```bash
terraform -chdir=terraform plan -out=tfplan
```
📸 `03-terraform/00-plan.png` (the "Plan: N to add" summary line plus a few resource names).
```bash
terraform -chdir=terraform apply tfplan
```
📸 `03-terraform/01-apply-complete.png` ("Apply complete! Resources: N added").

Click **Confirm subscription** in the SNS email. Then in the AWS console (region us-east-1):
- VPC → Your VPCs → `chatbot-ai` → Resource map tab. 📸 `03-terraform/02-vpc-resource-map.png`
- EKS → Clusters → `chatbot-ai`, status Active. 📸 `03-terraform/04-eks-active.png`
- RDS → Databases → `chatbot-ai` showing Multi-AZ = Yes. 📸 `03-terraform/06-rds-multi-az.png`
- RDS and ElastiCache → the small staging database and Valkey `chatbot-ai-stg`. 📸 `17-staging-data/00-staging-rds-valkey.png`
- Secrets Manager → list (names only, never open the values). 📸 `03-terraform/07-secrets-names.png`

Set the secrets (see guide B3; nothing to screenshot, never show values), then:
```bash
./scripts/push-evidence.sh "checkpoint 2: terraform and aws resources"
```

### CP3: platform tools
```bash
aws eks update-kubeconfig --name chatbot-ai
kubectl get nodes -L topology.kubernetes.io/zone
```
📸 `04-platform/01-nodes-two-azs.png` (two nodes, two different zones).
```bash
./scripts/bootstrap.sh
kubectl get pods -A
```
📸 `04-platform/02-pods-running.png` (all Running or Completed; wait and re-run if any are still starting).
```bash
helm list -A
```
📸 `04-platform/03-helm-list.png` (includes cluster-autoscaler and kyverno).
```bash
kubectl get imagevalidatingpolicy verify-signed-images -o yaml
```
📸 `15-kyverno/03-policy.png` (Deny, your repo workflow subject).
```bash
./scripts/push-evidence.sh "checkpoint 3: platform tools"
```

### CP4: pipeline, ArgoCD, production
GitHub → Settings → Environments. 📸 `02-github/05-environments.png`

Do guide steps B5 and B6 (variables, PR, merge). While the run waits for production approval:
- GitHub → Actions → the run. 📸 `05-pipeline-gitops/01-pipeline-green.png` (all jobs green up to the production gate).
- AWS console → ECR → `chatbot-ai` showing the pushed image. 📸 `05-pipeline-gitops/02-ecr-image.png`

Guide B7 (apply the ArgoCD apps). Port-forward and open ArgoCD:
```bash
kubectl -n argocd port-forward svc/argocd-server 8080:443
```
📸 `05-pipeline-gitops/03-argocd-synced.png` (dev and staging Synced and Healthy; blur nothing sensitive, never show the password).
```bash
kubectl -n chatbot-dev get pods; kubectl -n chatbot-staging get pods
```
📸 `05-pipeline-gitops/04-pods.png`
```bash
kubectl -n chatbot-staging logs job/$(kubectl -n chatbot-staging get jobs -o name | grep smoke | head -1 | cut -d/ -f2)
```
📸 `17-staging-data/00-smoke-job.png` (smoke Job passing).

GitHub → the run → **Review deployments**, before you click approve: 📸 `05-pipeline-gitops/07-prod-approval.png`. Approve. When ArgoCD shows all three apps:
📸 `05-pipeline-gitops/06-dev-staging-and-prod.png`
```bash
./scripts/push-evidence.sh "checkpoint 4: pipeline, argocd and production"
```

### CP5: edge, gate, branch protection, RBAC
Guide B9. After `terraform apply` with the ALB address:
```bash
URL=$(terraform -chdir=terraform output -raw cloudfront_url)
curl "$URL/api/ready"
```
In a browser open `$URL`, sign up, chat. 📸 `06-edge/01-chat-via-cloudfront.png` (blur the node label and email).
```bash
ALB=$(kubectl -n chatbot-prod get ingress chatbot -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
curl -m 5 -v "http://$ALB/health"
```
📸 `06-edge/02-alb-blocked.png` (timeout; blur the ALB hostname if you like).
```bash
curl -i "$URL/?q=<script>alert(1)</script>"
```
📸 `06-edge/03-waf-403.png`

AWS console → EC2 → Target groups → the prod target group → Targets healthy. 📸 `06-edge/04-target-group-healthy.png`
```bash
SHA=$(git log origin/deploy -1 --format=%s -- rendered/prod | sed "s/.*: //")   # the commit now deployed to prod
./scripts/verify-deploy.sh "$URL" "$SHA"
```
📸 `05-pipeline-gitops/08-verify-deploy.png`

Set `PROD_URL`, then protect `main` (guide B9 and B10):
```bash
gh variable set PROD_URL --body "$URL"
./scripts/protect-branches.sh
```
GitHub → Settings → Branches → rule for `main`. 📸 `11-test4-leak/07-branch-protection.png` (the three required checks listed).

RBAC (guide B11): run the four `kubectl --context viewer` commands. 📸 `05-pipeline-gitops/05-rbac-forbidden.png` (one image with allowed, Forbidden, `no`).
```bash
./scripts/push-evidence.sh "checkpoint 5: edge, gate, branch protection, rbac"
gh pr create --base main --head evidence-v2 --title "v2 evidence: build" --body "Screenshots and notes"
gh pr checks --watch && gh pr merge --squash --delete-branch=false
git switch main && git pull && git switch evidence-v2 && git merge main
```
**You now have a working system. Everything below is drills.**

---

## PART 3. Drills (run in this order)

Before starting: `URL=$(terraform -chdir=terraform output -raw cloudfront_url)`. Have a notes file open. Each drill states its pass criteria in [09](09-v2-build-day.md); read them first and do not change them after seeing results.

### Drill 8 (first, quick): logs reach CloudWatch → CP6
```bash
./scripts/verify-logs.sh "$URL"
```
📸 `07-observability/04-log-delivery.png` (found the unique id, or the failing output). If it fails, that is the finding: investigate (`kubectl -n amazon-cloudwatch get pods`, the log group list), write what you found, fix if it is cheap, re-run, and keep both screenshots.
```bash
./scripts/push-evidence.sh "drill 8: log delivery"
```

### Drill 7: database permissions and a staging-only failure → CP7
**(a) Permissions.** Run the Python block from drill 7(a) in [09](09-v2-build-day.md). 📸 `17-staging-data/01-role-privileges.png` (SELECT allowed, DROP, CREATE and UPDATE refused).

**(b) A failure only staging can catch.**
1. `git switch -c staging-db-break main`
2. Edit `k8s/overlays/staging/networkpolicy.yaml`: change the database egress port to `5433`.
3. `git commit -am "test: break staging db port" && git push -u origin staging-db-break && gh pr create --fill && gh pr checks --watch && gh pr merge --squash`
4. Watch the pipeline. Dev passes. Open ArgoCD for staging. 📸 `17-staging-data/02-staging-sync-failed.png` (sync failed or degraded).
5. ```bash
   kubectl -n chatbot-staging port-forward svc/chatbot 8082:80 &
   curl -s localhost:8082/api/ready | jq
   ```
   📸 `17-staging-data/03-ready-degraded.png`
6. GitHub → the run → Review deployments → **Reject** production. 📸 `17-staging-data/04-prod-approval-rejected.png`
7. Prove production is untouched: `kubectl -n chatbot-prod get pods` (same ages as before).
8. Revert: `git switch main && git pull && git revert --no-edit <the merge commit> ` on a branch, PR, merge. Confirm staging recovers.
```bash
./scripts/push-evidence.sh "drill 7: database permissions and staging failure"
```

### Drill 5: unsigned image refused → CP8
Run the drill 5 commands in [09](09-v2-build-day.md). Use a real pipeline tag in the second command: `aws ecr describe-images --repository-name chatbot-ai --query 'imageDetails[].imageTags' --output text`.
- 📸 `15-kyverno/01-unsigned-denied.png` (the Kyverno denial message for the `unsigned-test` image)
- 📸 `15-kyverno/02-signed-admitted.png` (`pod/image-check created`)

If both are denied, that is the finding. Check `kubectl -n kyverno logs deploy/kyverno-admission-controller | tail -30`. Capture it, then use the Audit fallback from guide B4 only if production pods are blocked.
```bash
./scripts/push-evidence.sh "drill 5: signed image verification"
```

### Drill 4: bad release, health gate and rollback → CP9
Terminal 1 (leave running):
```bash
while true; do printf '%s ' "$(date -u +%T)"; curl -s -o /dev/null -w "%{http_code}\n" -m 5 $URL/api/me; sleep 2; done | tee site-during-bad-release.log
```
Terminal 2:
```bash
git switch -c bad-release main
sed -i 's/memory: .*Mi/memory: 10Mi/' k8s/overlays/prod/deployment-patch.yaml   # check the diff: only the memory LIMIT must change
git diff
git commit -am "test: bad memory limit" && git push -u origin bad-release
gh pr create --fill && gh pr checks --watch && gh pr merge --squash
kubectl -n chatbot-prod get pods -w
```
Approve production when asked. Capture, in this order:
- 📸 `12-test5-k8s/02-crashloop.png` (new pod OOMKilled or CrashLoopBackOff, old pods Running)
- 📸 `12-test5-k8s/03-describe-oomkilled.png` (`kubectl -n chatbot-prod describe pod <new pod>`, the OOMKilled reason)
- Wait about 10 minutes for the gate. 📸 `12-test5-k8s/01-pipeline-red-verify.png` (Verify production step red)
- 📸 `12-test5-k8s/04-rollback-step.png` (the rollback step running)
- 📸 `12-test5-k8s/06-argocd-restored.png` (production Healthy again on the previous version)
- 📸 `12-test5-k8s/07-slack-alert.png` (Slack message; blur the workspace name if you want)
- Stop terminal 1 with Ctrl+C and show the log: `sort site-during-bad-release.log | cut -d' ' -f2 | sort | uniq -c`. 📸 `12-test5-k8s/05-site-never-down.png` (all 200s)

Then **revert the bad change on main** (otherwise the next run redeploys it): `git switch main && git pull && git switch -c revert-bad && git revert --no-edit <merge commit> && git push -u origin revert-bad && gh pr create --fill`, merge when checks pass, reject or approve the new run's production step as needed.
```bash
./scripts/push-evidence.sh "drill 4: bad release gate and rollback"
```

### Drill 3: leaked key → CP10
Part (a): run the commands in 09 drill 3(a) (use your real PR number). 
- 📸 `11-test4-leak/06-pr-merge-blocked.png` (PR page with `secrets-scan` failed and merge blocked, or the refused API response)
Part (b): rotate the key (09 drill 3(b); it keeps your other provider keys).
- 📸 `11-test4-leak/08-secret-rotated.png` (ExternalSecret `SecretSynced` and the rollout finished; no key values on screen)
- Revoke the old key in the provider console, then curl with the old key. 📸 `11-test4-leak/09-old-key-401.png` (blur the key you type, or use `<OLD>` in the command text).
- Chat with Ada again. 📸 `11-test4-leak/10-ada-after-rotation.png`
If Groq is not your provider, rotate whichever key Ada is actually using (Gemini: `GEMINI_API_KEY`) and say which.
```bash
./scripts/push-evidence.sh "drill 3: leaked key and rotation"
```

### Drill 2: threat detection → CP11
Run the drill 2 commands in 09 (WAF probes, pod exec, secret read, host-network pod, then `describe-alarms`). Time starts when you run them; write it down.
- 📸 `10-test3-threat/01-waf-blocks.png` (the two curls)
- 📸 `10-test3-threat/02-probe-commands.png` (the three kubectl probes)
- Wait up to 5 minutes. 📸 `10-test3-threat/03-alarms-in-alarm.png` (alarm table; `privileged-pod` may stay OK: record it honestly)
- 📸 `10-test3-threat/04-alert-email.png` (blur your address)
- AWS console → WAF → your web ACL → Sampled requests. 📸 `10-test3-threat/05-waf-sampled-requests.png`
```bash
./scripts/push-evidence.sh "drill 2: threat detection"
```

### Drill 6: autoscaling → CP12
Run the drill 6 commands in 09. Run `kubectl get nodes -w` in a second terminal first.
- 📸 `16-autoscaling/01-pods-pending.png` (`kubectl get pods -n default` with Pending pods)
- 📸 `16-autoscaling/02-scale-up-log.png` (autoscaler log line about scale up). If the deployment name is wrong: `kubectl -n kube-system get deploy`.
- 📸 `16-autoscaling/03-new-node-ready.png` (third node Ready)
- After `kubectl delete deploy scale-test`, wait up to 15 minutes. 📸 `16-autoscaling/04-scale-down.png` (node removed)
```bash
./scripts/push-evidence.sh "drill 6: node autoscaling"
```

### Drill 1: node loss and database failover through CloudFront → CP13
Do this after the others, because it disturbs the cluster. Follow drill 1 in 09 exactly (three terminals, note the termination time in UTC).
- 📸 `09-test2-az/01-before.png` (nodes in two zones, pods spread, k6 running)
- 📸 `09-test2-az/02-node-terminated.png` (the terminate command and the node going NotReady)
- 📸 `09-test2-az/03-k6-node-summary.png` (k6 summary after the node run)
- `./scripts/failure-windows.sh k6-node.log <time>`. 📸 `09-test2-az/04-failure-windows.png`
- Second run (database): 📸 `09-test2-az/05-rds-failover-events.png` ("Multi-AZ instance failover completed")
- 📸 `09-test2-az/06-k6-db-summary.png`
- 📸 `09-test2-az/07-pods-no-restarts.png` (`diff pods-before.txt pods-after.txt` shows no restart changes)
- 📸 `09-test2-az/08-recovered.png` (sign in, chat, `/api/ready` ok)
Say "simulated" in the report: this is a node and database failover, not a full zone outage.
```bash
./scripts/push-evidence.sh "drill 1: node loss and database failover"
```

### Drill 9 and observability: Ada and dashboards → CP14
Ada (record the 15 to 30 second video with the screen recorder, then take the stills): follow drill 9 in 09.
- 📸 `18-ada/01-signup.png`, `02-context-reply.png`, `03-network-response.png` (browser dev tools → Network → `/api/chat` → Response showing provider, model, latency), `04-second-user-isolated.png`
- Save the recording as `docs/screenshots/18-ada/ada-demo.mp4` (keep it under 25 MB; if bigger, make a GIF).

Observability:
```bash
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-prometheus 9090
```
Run `k6 run -e BASE_URL=$URL load-test/load.js` while viewing the dashboards.
- 📸 `07-observability/01-grafana.png` (request rate and p95 panels from the guide, no password visible)
- 📸 `07-observability/02-prometheus-targets.png` (Status → Targets, up)
- 📸 `07-observability/06-slack-pipeline-alerts.png`
```bash
./scripts/push-evidence.sh "drill 9 and observability: ada and dashboards"
```

---

## PART 4. Cost, teardown, wrap-up

### CP15: before teardown
Billing console → Cost Explorer (group by service). 📸 `13-cost/01-cost-explorer.png`. Billing → Credits. 📸 `13-cost/03-credits.png`
```bash
./scripts/push-evidence.sh "checkpoint 15: cost before teardown"
```

### CP16: teardown
```bash
./scripts/teardown.sh | tee teardown.log
```
📸 `14-teardown/01-destroy-complete.png` ("Destroy complete! Resources: N destroyed").
```bash
terraform -chdir=terraform state list        # must print nothing
./scripts/destroy-state.sh
./scripts/verify-clean.sh
```
📸 `14-teardown/02-verify-clean.png` (every section empty).
```bash
./scripts/push-evidence.sh "checkpoint 16: teardown verified"
```

### CP17: after the day
Write the drill reports in `docs/reports/` and update the results table in `docs/09-v2-build-day.md` (pass, fail, or not captured, against the criteria stated beforehand), `README.md`, and `docs/05-cost.md`.
Next day and after 48 hours: Billing → Bills. 📸 `13-cost/02-final-bill.png`. Fill `[AMOUNT]` in `docs/07-linkedin-post.md` with the settled number only.
```bash
./scripts/push-evidence.sh "final: results, cost and reports"
gh pr create --base main --head evidence-v2 --title "v2 evidence: results" --body "Final screenshots, reports, cost"
gh pr checks --watch && gh pr merge --squash --delete-branch=false
```

## If a screenshot has something sensitive after you pushed
Blur it, replace the file, and run `push-evidence.sh` again. The old image stays in Git history, so if it showed a key, **rotate the key** (drill 3b); if it showed an account ID or IP, that is low risk but consider deleting and recreating the branch before merging.
