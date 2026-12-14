# Version 2: build day runbook and drills

Version 1 (8 to 9 December 2026) proved the platform and left some tests unproven. Version 2 fixes the
app and the controls, then repeats the weak drills. **Every drill below has its pass criteria written
before it runs.** If a drill fails, the report says so; the criteria are not edited afterwards.

Status: **run on AWS from 12 December 2026 and torn down afterwards.** Nine drills were run; the results table below links each report. Version 1 stays documented as it was.

## Results
Pass criteria were written before each run and not edited afterwards.

| Drill | Result | Report |
|---|---|---|
| 1 Node loss under load | Partly proven: 5 of 1504 requests failed (0.33%) with a node terminated; the termination time was not recorded, and the database failover run was not repeated in version 2 | [report](reports/v2-drill1-node-loss.md) |
| 2 Threat detection | Pass after a fix: WAF blocked both probes; secret-read alarm fired 1 min 42 s after the probe; the pod-exec alarm failed first (filter only matched the audit verb `create`), then passed | [report](reports/v2-drill2-threat-detection.md) |
| 3 Leaked key | Pass: scan failed the pull request, rotation reached production, old key returned 401 | [report](reports/drill-3-report.md) |
| 4 Bad release | Pass: health gate failed the release, rollback ran, no 502 or 503 seen | [report](reports/drill-4-report.md) |
| 5 Unsigned image | Pass: unsigned image refused, signed image admitted | [report](reports/drill-5-report.md) |
| 6 Autoscaling | Pass: a node was added for pending pods and removed afterwards; timings not recorded | [report](reports/drill-6-report.md) |
| 7 Staging data | Pass: application login cannot drop, create or update; a staging-only fault broke staging while dev passed and production was not promoted | [report](reports/13-drill7-staging-data-report.md) |
| 8 Log delivery | Pass: a request id was found in CloudWatch on the first search | [report](reports/v2-drill8-log-delivery.md) |
| 9 Ada | Partly proven: context kept and a second user isolated; the observability screenshots are from version 1 | [report](reports/drill-9-report.md) |

Defects the drills found and fixed: the pod-exec alarm filter, an automatic rollback step that could never have run, and a promote script that left the workflow on the wrong branch.

Not proven: a real zone outage (a node was terminated, not a zone), the termination time in drill 1, HTTPS on the edge, GuardDuty, and separate clusters. CI cannot see staging, so a person reads ArgoCD before approving production.

## What changed from version 1

| Area | Version 1 | Version 2 | Proven by |
|---|---|---|---|
| App | One shared reply cache, no accounts, fake or paid model | **Ada**: sign-up and sign-in, per-user memory and cache keys, free OpenAI-compatible models (Groq, then Gemini as fallback) | local tests, drill 9 and the recording |
| Deployment reliability | Green pipeline while a pod crash-looped | Post-sync smoke check in the cluster, a production gate in CI that waits for the new version, automatic rollback | drill 4 |
| Secrets | Scan ran, merge button still enabled | Branch protection requires `secrets-scan`, `test`, `iac-scan`; leaked-key rotation drill | drill 3 |
| High availability | Load test hit a dead port-forward | Load test through the public CloudFront URL, signed in, with timestamped failures | drill 1 |
| Image trust | Signed, never checked | Kyverno rejects images not signed by this repo's pipeline | drill 5 |
| Database access | App used the admin login and created tables itself | App uses `ada_app` (rows only); a migration Job with the admin login runs before each sync | drill 7 |
| Staging | No data layer | Small separate RDS and Valkey, so data problems show up before production | drill 7 |
| Scaling | Fixed two nodes | Cluster Autoscaler, 2 to 4 nodes | drill 6 |
| Logs | Never confirmed | `verify-logs.sh` looks for a unique request id in CloudWatch | drill 8 |
| Threat detection | Alarms built, never fired | Fire all three audit-log alarms on purpose | drill 2 |
| Terraform state | S3 plus DynamoDB lock | S3 native locking (`use_lockfile`), Terraform 1.11+ | `terraform init` |

Kept as documented design, not built: HTTPS between CloudFront and the ALB, GuardDuty, separate
accounts or clusters. See "If this were a real product" in [decisions](03-decisions-and-tradeoffs.md).

## Before the day (about an hour, no AWS cost)
1. `terraform version` must be 1.11 or newer. Run `terraform fmt -recursive terraform` and `terraform -chdir=terraform validate` after `init`.
2. Create free keys at Groq (console.groq.com) and Google AI Studio (aistudio.google.com/apikey). Check them: `GROQ_API_KEY=... GEMINI_API_KEY=... ./scripts/check-llm.sh`. It prints the model names each key accepts; if a default model name is wrong, set `GROQ_MODEL` / `GEMINI_MODEL` (or edit `app/llm.py`).
3. Try Ada locally: put `GROQ_API_KEY=...` in a `.env` file, run `docker compose up --build`, open http://localhost:8000.
4. Run the tests with real backends: `docker compose up -d db redis`, then `TEST_DB_HOST=localhost TEST_REDIS_HOST=localhost pytest`.
5. Use a stable network (not a phone hotspot) and run `./scripts/preflight.sh`.
6. Check your Free-plan credit and that the AWS Budgets alert still reaches you.

## Timeline (estimates, not measurements)
| Step | Time |
|---|---|
| Preflight, state bucket, `terraform apply` | 45 to 75 min |
| Secrets, `bootstrap.sh`, ArgoCD apps, first pipeline run through dev, staging and prod | 60 to 90 min |
| Set repository variables, branch protection, take the "working system" screenshots | 20 min |
| Drills 1 to 9 | 3 to 4 hours |
| Ada recording | 15 min |
| Teardown and `verify-clean.sh` | 30 min |

Plan for about 9 hours including breaks, and about $10 to $15 of AWS spend at the planning rate.

## Setup differences from version 1
- Model keys: `chatbot/llm` (shared by all environments) replaces the per-environment OpenAI secrets.
  ```bash
  read -rsp "Groq key: " G; echo; read -rsp "Gemini key (optional): " M; echo
  aws secretsmanager put-secret-value --secret-id chatbot/llm \
    --secret-string "{\"GROQ_API_KEY\":\"$G\",\"GEMINI_API_KEY\":\"$M\"}"; unset G M
  ```
  To require an invite code at sign-up, add `"INVITE_CODE":"your-code"` to that JSON.
- After the edge stage, set the repository variable the production gate needs:
  `gh variable set PROD_URL --body "$(terraform -chdir=terraform output -raw cloudfront_url)"`. Until it is set, production deploys are not verified (the pipeline prints a warning).
- Branch protection (after the first green pipeline): `./scripts/protect-branches.sh`. From then on, changes reach `main` through pull requests.
- `bootstrap.sh` now also installs the Cluster Autoscaler and Kyverno. Record `helm list -A`.
- Terraform creates the staging database and cache; ArgoCD runs the migration Job before each sync of staging and production, and a smoke Job after each sync of every environment.

## Drills

### Drill 1: lose a node, then fail over the database, through CloudFront
**Hypothesis.** Two replicas in two zones keep serving when one node dies, and the connection pool recovers on its own after a database failover.

**Pass criteria (fixed in advance)**
- Node loss: fewer than 5% of requests fail in the 5 minutes after the instance is terminated, and the last failure comes within 120 seconds of termination.
- Replacement node reaches `Ready` within 10 minutes.
- Database failover: requests succeed again within 180 seconds of the failover starting, with **no pod restarts** (restart counts unchanged).
- The RDS event list shows "Multi-AZ instance failover completed".
- After both: sign-in and chat still work, and `/api/ready` reports `ok`.

**Run** (three terminals)
```bash
URL=$(terraform -chdir=terraform output -raw cloudfront_url)
k6 run -e BASE_URL=$URL -e DURATION=8m load-test/load.js 2>&1 | tee k6-node.log       # terminal 1
kubectl get nodes -L topology.kubernetes.io/zone -w                                      # terminal 2
kubectl -n chatbot-prod get pods -o wide -w                                              # terminal 3
```
After 2 minutes of steady load, note the time (UTC) and terminate the node in zone `us-east-1a`:
```bash
ID=$(aws ec2 describe-instances --filters Name=tag:eks:cluster-name,Values=chatbot-ai \
  Name=availability-zone,Values=us-east-1a Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
aws ec2 terminate-instances --instance-ids $ID
```
When k6 finishes: `./scripts/failure-windows.sh k6-node.log <termination-time-UTC>`.

Then, in a **second** run, so the two events are measured separately:
```bash
kubectl -n chatbot-prod get pods > pods-before.txt
k6 run -e BASE_URL=$URL -e DURATION=6m load-test/load.js 2>&1 | tee k6-db.log
# after 2 minutes:
aws rds reboot-db-instance --db-instance-identifier chatbot-ai --force-failover
aws rds describe-events --source-type db-instance --source-identifier chatbot-ai --duration 30 \
  --query 'Events[].[Date,Message]' --output text
kubectl -n chatbot-prod get pods > pods-after.txt && diff pods-before.txt pods-after.txt
```
This simulates **losing a node and the primary database**, not a whole zone: the zone's NAT gateway, subnets and load-balancer targets stay up. Say "simulated" when you write it up.

📸 `09-test2-az/01-before.png`, `02-node-terminated.png`, `03-k6-node-summary.png`, `04-failure-windows.png`, `05-rds-failover-events.png`, `06-k6-db-summary.png`, `07-pods-no-restarts.png`, `08-recovered.png`

### Drill 2: threat detection (WAF and audit-log alarms)
**Pass criteria.** The WAF returns 403 for both probes. Within 5 minutes of the commands below, the alarms `chatbot-ai-audit-pod-exec` and `chatbot-ai-audit-secret-read` are `ALARM` and an alert email arrives. The `privileged-pod` alarm is reported honestly either way (the audit policy may not record the request body).
```bash
curl -i "$URL/?q=<script>alert(1)</script>"                 # expect 403
curl -i "$URL/?id=1%27%20OR%20%271%27=%271"                 # expect 403 or 200; record which
kubectl -n chatbot-prod exec deploy/chatbot -- python -c "print('probe')"        # pod-exec
kubectl -n chatbot-prod get secret chatbot-env -o name                           # secret-read
kubectl -n chatbot-dev run hn --image=busybox --restart=Never \
  --overrides='{"spec":{"hostNetwork":true}}' -- sleep 5                         # privileged-pod (admission will refuse it)
aws cloudwatch describe-alarms --alarm-name-prefix chatbot-ai-audit \
  --query 'MetricAlarms[].[AlarmName,StateValue]' --output table
```
📸 `10-test3-threat/01-waf-blocks.png`, `02-probe-commands.png`, `03-alarms-in-alarm.png`, `04-alert-email.png`, `05-waf-sampled-requests.png`

### Drill 3: a leaked key (branch protection and rotation)
**Pass criteria.** (a) With protection on, a pull request containing a random fake key fails `secrets-scan` and the merge is refused by GitHub. (b) After rotating the model key in Secrets Manager, production answers with the new key within 5 minutes, and the old key is rejected by the provider.

(a)
```bash
./scripts/protect-branches.sh
git switch -c leak-test-2
printf 'payment_api_key = "%s"\n' "$(openssl rand -hex 20)" > app/leak.py
git add app/leak.py && git commit -m "test: fake leaked key" && git push -u origin leak-test-2
gh pr create --fill
gh pr checks --watch
gh api -X PUT repos/DevOpsAvatar/chatbot-ai-project/pulls/<number>/merge   # expect: refused, required check failing
gh pr close <number> --delete-branch
```
(b) Treat the Groq key as leaked:
```bash
# create a new key in the Groq console, then:
read -rsp "NEW Groq key: " G; echo
# keep the other providers' keys: read the current secret, change only GROQ_API_KEY
CUR=$(aws secretsmanager get-secret-value --secret-id chatbot/llm --query SecretString --output text)
aws secretsmanager put-secret-value --secret-id chatbot/llm \
  --secret-string "$(echo "$CUR" | jq -c --arg g "$G" '.GROQ_API_KEY=$g')"; unset G CUR
kubectl -n chatbot-prod get externalsecret chatbot-env -w       # wait for SecretSynced
kubectl -n chatbot-prod rollout restart deploy/chatbot           # pods read keys at start
kubectl -n chatbot-prod rollout status deploy/chatbot
# revoke the OLD key in the Groq console, then prove it is dead:
curl -s -o /dev/null -w "%{http_code}\n" -H "Authorization: Bearer <OLD KEY>" https://api.groq.com/openai/v1/models   # expect 401
```
Chat in the UI again and confirm Ada still answers. Remember that deleting a leaked secret from Git does not make it safe: rotation is the fix.

📸 `11-test4-leak/06-pr-merge-blocked.png`, `07-branch-protection.png`, `08-secret-rotated.png`, `09-old-key-401.png`, `10-ada-after-rotation.png`

### Drill 4: a bad release must not reach users (health gate and rollback)
**Pass criteria.** A change that builds and passes tests but crash-loops in production (a 10Mi memory limit) makes the `deploy-prod` job go red at "Verify production", the rollback step restores the previous deploy commit, the public site never stops answering, and Slack reports the failure.

Open a pull request that sets `limits: { memory: 10Mi }` in `k8s/overlays/prod/deployment-patch.yaml`, merge it, and approve production when asked. In another terminal, run before and during:
```bash
while true; do printf '%s ' "$(date -u +%T)"; curl -s -o /dev/null -w "%{http_code}\n" -m 5 $URL/api/me; sleep 2; done | tee site-during-bad-release.log
kubectl -n chatbot-prod get pods -w
```
Expected sequence: new pod `OOMKilled` then `CrashLoopBackOff`, old pods keep serving (rolling update with `maxUnavailable: 0`), `verify-deploy.sh` times out after 10 minutes, `rollback.sh` reverts the `deploy(prod)` commit and ArgoCD restores the previous version. **Afterwards open a pull request that reverts the bad change on `main`**, otherwise the next pipeline run redeploys it. This drill tests the gate, so staging (which has its own limits) is not affected.

📸 `12-test5-k8s/01-pipeline-red-verify.png`, `02-crashloop.png`, `03-describe-oomkilled.png`, `04-rollback-step.png`, `05-site-never-down.png`, `06-argocd-restored.png`, `07-slack-alert.png`

### Drill 5: an unsigned image is refused
**Pass criteria.** A pod using an image pushed by hand (no pipeline signature) is denied by Kyverno with an image-verification message; the same pod using a pipeline-built tag is admitted.
```bash
ECR=$(terraform -chdir=terraform output -raw ecr_repository_url)
aws ecr get-login-password | docker login --username AWS --password-stdin ${ECR%%/*}
docker pull busybox && docker tag busybox $ECR:unsigned-test && docker push $ECR:unsigned-test
cat > pod.yaml <<YAML
apiVersion: v1
kind: Pod
metadata: { name: image-check }
spec:
  securityContext: { runAsNonRoot: true, runAsUser: 10001, seccompProfile: { type: RuntimeDefault } }
  containers:
    - name: c
      image: IMAGE
      command: ["sleep", "30"]
      securityContext: { allowPrivilegeEscalation: false, capabilities: { drop: [ALL] } }
YAML
sed "s#IMAGE#$ECR:unsigned-test#" pod.yaml | kubectl -n chatbot-dev apply -f -        # expect: denied by Kyverno
sed "s#IMAGE#$ECR:<a pipeline tag>#" pod.yaml | kubectl -n chatbot-dev apply -f -     # expect: created
kubectl -n chatbot-dev delete pod image-check --ignore-not-found
```
If both are denied, check `kubectl -n kyverno logs deploy/kyverno-admission-controller` for registry-credential errors (see the note in `platform/kyverno-values.yaml`) and report that as the finding.

📸 `15-kyverno/01-unsigned-denied.png`, `02-signed-admitted.png`, `03-policy.png`

### Drill 6: node autoscaling
**Pass criteria.** Pods that cannot be scheduled make the autoscaler add a node that becomes `Ready` within 6 minutes; after the load is removed, the extra node is removed within 15 minutes. If the 4-node limit is reached, that is recorded as a finding, not hidden.
```bash
kubectl create deployment scale-test --image=registry.k8s.io/pause:3.10 --replicas=3 -n default
kubectl -n default set resources deploy/scale-test --requests=cpu=1500m
kubectl get nodes -w &
kubectl -n kube-system logs deploy/cluster-autoscaler-aws-cluster-autoscaler -f | grep -i -E "scale|max node"
kubectl delete deploy scale-test -n default        # then watch the scale-down
```
📸 `16-autoscaling/01-pods-pending.png`, `02-scale-up-log.png`, `03-new-node-ready.png`, `04-scale-down.png`

### Drill 7: database permissions, and a failure only staging can catch
**Pass criteria.** (a) From a running staging pod, the application login can read and write messages but `DROP TABLE`, `CREATE TABLE` and `UPDATE users` are refused. (b) A change that is harmless in dev (which has no database) breaks in staging, and production is never promoted.

(a)
```bash
kubectl -n chatbot-staging exec -i deploy/chatbot -- python - <<'PY'
import os, psycopg
c = psycopg.connect(host=os.environ["DB_HOST"], user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"], dbname="chatbot", sslmode="require")
for sql in ["SELECT count(*) FROM messages", "DROP TABLE messages", "CREATE TABLE evil (id int)", "UPDATE users SET name = 'x'"]:
    try:
        c.execute(sql); print("ALLOWED :", sql)
    except Exception as e:
        print("REFUSED :", sql, "->", type(e).__name__); c.rollback()
PY
```
(b) In a pull request, change the staging network policy (`k8s/overlays/staging/networkpolicy.yaml`) so the database port is wrong (5433). Merge it. Dev passes (no database). In staging the post-sync smoke check fails (ArgoCD shows the sync failed, `/api/ready` reports `degraded`). **Reject the production approval** and show that production is untouched. Then revert the change.
Honest limit: CI cannot see the staging result (it holds no cluster credentials), so the approver reads ArgoCD before approving. A webhook from ArgoCD to GitHub would close this gap.

📸 `17-staging-data/01-role-privileges.png`, `02-staging-sync-failed.png`, `03-ready-degraded.png`, `04-prod-approval-rejected.png`

### Drill 8: do application logs reach CloudWatch?
**Pass criteria.** `./scripts/verify-logs.sh $URL` finds its unique request id in the cluster's application log group within 3 minutes. If it does not, the investigation (add-on pods, log group list, agent logs) is the finding.
📸 `07-observability/04-log-delivery.png`

### Drill 9: Ada, with a real model
**Pass criteria.** Sign up, chat, ask a follow-up that only makes sense with the earlier message, and the reply shows the provider, model and latency under it. A second account does not see the first account's chat. Cut a 15 to 30 second recording:
1. Open the CloudFront URL, create an account (about 5 seconds).
2. Send: "My coworker brought her ex to the office party." Wait for Ada's reply.
3. Send: "What did I just tell you?" Ada should refer back to the coworker and the party.
4. Open the browser's network tab, click the `/api/chat` response, and show `provider`, `model` and `latency_ms`. Optionally show the Groq console usage page.

Keep the recording free of your email, keys and AWS account id.
📸 `18-ada/01-signup.png`, `02-context-reply.png`, `03-network-response.png`, `04-second-user-isolated.png`

## Evidence rules
- Capture the screenshot for each drill the moment it happens; write the time next to it.
- Blur account ids, emails, keys and webhook URLs before committing.
- Write each report from what the screenshots show. Anything not captured is listed as not captured.
