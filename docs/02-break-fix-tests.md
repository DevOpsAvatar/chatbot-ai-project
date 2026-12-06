# Break and fix: 5 tests

These are drills on your own lab. For each one record the **timeline** (broke, detected, fixed), then fill in the report template at the bottom. Keep real output; if something behaves differently from "Expect", write that down. It is better evidence than a perfect run.

## Test 1: Broken CI/CD pipeline
**Break**
```bash
sed -i 's/status_code == 200$/status_code == 201/' app/tests/test_main.py
git commit -am "test: break health check on purpose" && git push
gh run watch
```
**Expect:** `test` fails, `build-and-release` is skipped, Slack says FAILED, ECR gets no new image, the live site is unchanged.
**Diagnose:** `gh run view --log-failed`
**Fix:** `git revert --no-edit HEAD && git push` (reject the production approval for the revert run unless you want to deploy it)
📸 `08-test1-cicd/01-failed-run.png`, `02-error-log.png`, `03-slack-failed.png`, `04-site-still-up.png`, `05-green-again.png`

## Test 2: Losing an Availability Zone
This simulates losing compute and primary data nodes in one zone. It does not take down the ALB or NAT gateway there, so say "simulated" in your write-up.

Terminal 1: `k6 run -e BASE_URL=$URL load-test/load.js` (raise the WAF limit first, as in stage 7)
Terminal 2: `kubectl get nodes -L topology.kubernetes.io/zone -w`

**Break**
```bash
aws rds describe-db-instances --db-instance-identifier chatbot-ai --query 'DBInstances[0].[AvailabilityZone,SecondaryAvailabilityZone]'
IDS=$(aws ec2 describe-instances --filters Name=availability-zone,Values=us-east-1a \
  Name=tag:eks:cluster-name,Values=chatbot-ai Name=instance-state-name,Values=running \
  --query 'Reservations[].Instances[].InstanceId' --output text)
aws ec2 terminate-instances --instance-ids $IDS
aws rds reboot-db-instance --db-instance-identifier chatbot-ai --force-failover
aws elasticache test-failover --replication-group-id chatbot-ai --node-group-id 0001
```
**Expect:** the remaining pods keep serving; a few errors are possible; the node group launches a replacement; database and cache primaries move.
**Verify:** k6 error rate, `kubectl -n chatbot-prod get pods -o wide`, RDS > Logs and events.
**Fix:** node replacement is automatic. Rebalance pods: `kubectl -n chatbot-prod rollout restart deploy/chatbot`.

**Bonus, failover page:**
```bash
kubectl -n argocd patch application chatbot-prod --type merge -p '{"spec":{"syncPolicy":null}}'
kubectl -n chatbot-prod delete hpa chatbot && kubectl -n chatbot-prod scale deploy chatbot --replicas=0
DIST=$(aws cloudfront list-distributions --query 'DistributionList.Items[0].Id' --output text)
aws cloudfront create-invalidation --distribution-id $DIST --paths '/*'
# open $URL: the S3 page appears. ChatbotUnavailable should alert.
kubectl apply -f gitops/argocd.yaml      # restore
```
(`DIST` assumes this is your only distribution.)
📸 `09-test2-az/01-before.png`, `02-node-terminated.png`, `03-k6-during.png`, `04-rds-failover-events.png`, `05-failover-page.png`, `06-recovered.png`

## Test 3: Threat detection (EKS audit-log alarms)
GuardDuty is blocked on the AWS Free plan (`SubscriptionRequiredException`, seen in the rehearsal), so detection is built from the EKS audit log: CloudWatch metric filters and alarms that notify the SNS topic (email, and Slack through the same path). Three detections exist: `pod-exec`, `secret-read` (chatbot-prod, non-system users) and `privileged-pod` (hostNetwork). The trade-off is in the decisions doc: audit-log rules catch only what we wrote a rule for, while GuardDuty also adds threat intelligence and anomaly detection.

**Break** (simulates an intruder who got `kubectl` access and went looking around)
```bash
POD=$(kubectl -n chatbot-prod get pod -l app=chatbot -o name | head -1)
kubectl -n chatbot-prod exec $POD -- id           # shell in a prod pod: should alarm
kubectl -n chatbot-prod get secrets               # human reading secrets: should alarm
```
If `exec` is refused (read-only root, no shell), the attempt is still logged and still alarms. That is fine.

**Expect:** within 1 to 5 minutes the CloudWatch alarms `chatbot-ai-audit-pod-exec` and `chatbot-ai-audit-secret-read` go to ALARM and an email arrives. Audit logs have a delay of about a minute or two.
```bash
aws cloudwatch describe-alarms --alarm-name-prefix chatbot-ai-audit --query 'MetricAlarms[].[AlarmName,StateValue]' --output table
aws logs tail /aws/eks/chatbot-ai/cluster --log-stream-name-prefix kube-apiserver-audit --since 10m --filter-pattern '"exec"' | head
```
**Respond:** find who did it from the audit entry (`user.username`, `sourceIPs`, `userAgent`); `kubectl get pods -A -o wide`; check what the identity can reach (`kubectl auth can-i --list --as=<user>`); in a real incident remove or rotate that identity's access, rotate secrets in `chatbot-prod`, and replace the node if it was compromised.
**Harden:** the `default` namespace has no egress policy or Pod Security level. Add both and show the difference. Also state what this setup would miss (crypto-mining traffic, known-bad IPs) and say that GuardDuty on a Paid plan is the next step.
📸 `10-test3-threat/01-test-command.png`, `02-alarm-in-alarm.png`, `03-email.png`, `04-audit-log-entry.png`, `05-contained.png`

## Test 4: Credential leak
Use only a random fake value. Never a real key.

**Part A, blocked before production**
```bash
git checkout -b leak-test
echo "payment_api_key = \"$(openssl rand -hex 20)\"" > app/leak.py
git add app/leak.py && git commit -m "leak drill"          # pre-commit should block
git commit --no-verify -m "leak drill" && git push -u origin leak-test
gh pr create --fill                                        # secrets-scan should fail
```
Clean up: `gh pr close leak-test --delete-branch; git checkout main; git branch -D leak-test`

**Part B, it reached production anyway**
Simulates someone bypassing CI by pushing to the unprotected `deploy` branch.
```bash
git fetch origin && git checkout -B deploy origin/deploy
GOOD=$(git rev-parse HEAD)
sed -i "/^kind: Deployment$/,/^  name: chatbot$/ s/^  name: chatbot$/  annotations:\n    payment_api_key: \"$(openssl rand -hex 20)\"\n  name: chatbot/" rendered/prod/all.yaml
git diff    # confirm the annotation was added before committing
git commit --no-verify -am "drill: leaked fake key" && git push
```
**Detect:** `gh workflow run ci-cd` (secrets-scan covers all branches), and `kubectl -n chatbot-prod get deploy chatbot -o yaml | grep payment`.
**Fix, in this order**
1. **Revoke or rotate first.** A leaked secret stays leaked after you delete it. For the fake key, write the rotation you would do. To practise, put a new fake value in `chatbot/prod/openai`, wait a minute, and `kubectl -n chatbot-prod rollout restart deploy/chatbot`.
2. Remove it from the running system and the branch: `git reset --hard $GOOD && git push --force-with-lease` (acceptable here: you own this drill branch), then `git checkout main`.
3. Check CloudTrail and provider logs for use of the key.
4. Close the gap: restrict who can push to `deploy` (a ruleset that still allows the pipeline), keep push protection on.

If gitleaks does not flag your value, generate another and note it: scanners are not perfect.
📸 `11-test4-leak/01-precommit-block.png`, `02-pr-blocked.png`, `03-leak-in-cluster.png`, `04-scan-detects.png`, `05-fixed.png` (blur even fake keys)

## Test 5: Kubernetes production issue (OOMKilled)
**Part A: the environments stop a bad change**
```bash
git checkout main
sed -i 's/memory: 128Mi/memory: 20Mi/; s/memory: 256Mi/memory: 20Mi/' k8s/base/deployment.yaml
git commit -am "drill: bad memory limit" && git push
kubectl -n chatbot-dev get pods -w          # fails here first
```
In GitHub, **reject** the production approval. Confirm `kubectl -n chatbot-prod get pods` is untouched, then `git revert --no-edit HEAD && git push`.

**Part B: break production** (a bad release that got past review)
```bash
git fetch origin && git checkout -B deploy origin/deploy
sed -i 's/memory: 128Mi/memory: 20Mi/; s/memory: 256Mi/memory: 20Mi/' rendered/prod/all.yaml
git commit -am "drill: memory limit too low" && git push
git checkout main
```
**Expect:** new pods are OOMKilled or fail to start; old pods keep serving because `maxUnavailable: 0`; after a few restarts `ChatbotCrashLooping` reaches Slack and Gmail.
**Debug**
```bash
kubectl -n chatbot-prod get pods
kubectl -n chatbot-prod describe pod <failing-pod>        # Last State, Reason, Events
kubectl -n chatbot-prod logs <failing-pod> --previous
kubectl -n chatbot-prod get events --sort-by=.lastTimestamp | tail -20
kubectl -n chatbot-prod rollout status deploy/chatbot --timeout=60s
```
Note why `kubectl rollout undo` is the wrong fix here: ArgoCD self-heal would re-apply what is in Git.
**Fix**
```bash
git checkout deploy && git revert --no-edit HEAD && git push && git checkout main
kubectl -n chatbot-prod get pods -w
```
📸 `12-test5-k8s/00-dev-fails-prod-rejected.png`, `01-crashloop.png`, `02-describe-oom.png`, `03-slack-alert.png`, `04-gmail-alert.png`, `05-argocd-degraded.png`, `06-git-revert.png`, `07-healthy.png`

## Report template (copy once per test into `docs/reports/`)
```
# Test N: <name>
Date:
What I broke:
How I detected it (alert/tool, time to detect):
Impact on users:
Root cause:
Fix (commands/commits):
Time to recover:
Prevention:
Evidence: ![..](../screenshots/<folder>/<file>.png)
```
