# Test 3: Threat detection and blocking

**Date:** 8 December 2026, about 23:18 (West Africa Time) for the probe shown below
**Environment:** production edge (CloudFront + AWS WAF in front of the ALB)

## Scope, stated honestly
Threat detection in this project has two layers:

| Layer | What it does | Tested in this run? |
|---|---|---|
| **AWS WAF on CloudFront** | Blocks malicious requests before they reach the load balancer | **Yes** (this report) |
| **EKS audit-log alarms** (CloudWatch metric filters and alarms on `kubectl exec`, secret reads in `chatbot-prod`, hostNetwork pods, notifying SNS) | Detects suspicious activity inside the cluster | **No.** Built and deployed by Terraform, but not exercised before the infrastructure was destroyed |

GuardDuty was the original plan. It is blocked on the AWS Free plan (`SubscriptionRequiredException`), so it was replaced by the audit-log alarms above. See `docs/03-decisions-and-tradeoffs.md`.

## Objective
Show that a malicious request is stopped at the edge and never reaches the application.

## Execution
A cross-site scripting probe was sent to the CloudFront URL, from the terminal and from a browser:
```bash
curl -i "https://<distribution>.cloudfront.net/?q=<script>alert(1)</script>"
```

## Results
- CloudFront answered **`HTTP/2 403`** with `x-cache: Error from cloudfront` and the message "Request blocked" (`01-test-command.png`).
- The same URL in a browser returned the CloudFront 403 page (`02-waf-blocked-browser.png`).
- The request was refused at the edge, so the ALB and the pods never saw it.
- The WAF web ACL has three AWS managed rule groups (Common, Known Bad Inputs, SQL injection) and a rate limit of 2000 requests per 5 minutes. The XSS probe most likely matched the Common rule set. The exact rule name was not captured, so that is not claimed as fact.

## What was not captured
- The WAF sampled request showing which rule matched.
- Any audit-log alarm, email or CloudWatch alarm state, because that part was not run.

## Why this design, and its limits
- **WAF blocks known patterns.** It stops common web attacks cheaply and early, but it only knows what its rules describe. It does not detect an attacker who already has valid credentials.
- **Audit-log alarms cover that gap** for the cases we wrote rules for (shell into a pod, reading prod secrets, hostNetwork pods). They do not find unknown behaviour, crypto-mining or traffic to known-bad addresses. GuardDuty on a paid plan adds that.
- **The edge lock matters.** The ALB only accepts traffic carrying the CloudFront custom header, so the WAF cannot be bypassed by calling the ALB directly (`06-edge/02-alb-blocked.png`).

## To finish this test properly (needs the cluster running)
```bash
POD=$(kubectl -n chatbot-prod get pod -l app=chatbot -o name | head -1)
kubectl -n chatbot-prod exec $POD -- id
kubectl -n chatbot-prod get secrets
aws cloudwatch describe-alarms --alarm-name-prefix chatbot-ai-audit --query 'MetricAlarms[].[AlarmName,StateValue]' --output table
```
Expected: the `chatbot-ai-audit-pod-exec` and `chatbot-ai-audit-secret-read` alarms go to ALARM and an email arrives within a few minutes.

## Evidence
- `10-test3-threat/01-test-command.png`: `curl` probe and the 403 response.
- `10-test3-threat/02-waf-blocked-browser.png`: the same block in a browser.
