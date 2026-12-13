# Version 2, drill 2: threat detection (WAF and audit-log alarms)

Date: 2026-12-13
Environment: production (CloudFront and AWS WAF in front of the ALB; EKS audit logs in CloudWatch)
This is the version 2 retry of [test 3 from version 1](10-test3-threat-report.md), where only the WAF block was proven and the audit-log alarms were never fired.

## Pass criteria (fixed before the run)
1. The WAF returns 403 for the script probe. The SQL-injection probe is recorded as whatever it returns.
2. Within 5 minutes of the probes, the alarms `chatbot-ai-audit-pod-exec` and `chatbot-ai-audit-secret-read` are in `ALARM` and an alert email arrives.
3. The `privileged-pod` alarm is reported honestly either way (the audit policy may not record the request body).

## Verdict
| Part | Result |
|---|---|
| WAF blocks both probes (criterion 1) | **Pass** |
| `secret-read` alarm fires (criterion 2) | **Pass**: `ALARM` at 19:41:35 UTC, 1 minute 42 seconds after the probe at 19:39:53 UTC |
| `pod-exec` alarm fires (criterion 2) | **Fail on the first run, pass after a fix and a retest** |
| Alert email received (criterion 2) | **Pass for both alarms** (`secret-read` email at 20:41 Lagos time, `pod-exec` email at 21:11, each matching its alarm timestamp) |
| `privileged-pod` alarm (criterion 3) | Stayed `OK`; the pod was refused before it was created |

## What happened, in order
**Attempt 1 (first run of the probes).** The WAF half worked: both probes were blocked at CloudFront, and the WAF dashboard shows the two rules that matched (`CrossSiteScripting_QueryArguments` and `SQLI_QueryArguments`). None of the three audit-log alarms changed state and no email arrived. The alarm history showed the alarms had only ever moved from `INSUFFICIENT_DATA` to `OK`. Audit logging was switched on and the audit streams were receiving events, so the logging path itself was healthy. Afterwards `kubectl` was found unable to reach the cluster, because the API endpoint only accepts one allowed IP address and the machine's public address had changed. Whether `kubectl` was already blocked when the first probes ran was not confirmed, so the cause of the missing alarms in attempt 1 is probable, not proven.

**Fix to access.** The allowed address list was updated (`aws eks update-cluster-config`, then `my_ip_cidr` in the tfvars file).

**Attempt 2 (retest, 2026-12-13 19:39:53 UTC).** Both WAF probes returned 403 within a second of each other. `kubectl exec` printed `probe` and the secret read printed `secret/chatbot-env`, so both reached the cluster. The hostNetwork pod was refused by the cluster's Pod Security `restricted` policy.
- The `secret-read` alarm reached `ALARM` at 19:41:35 UTC, 1 minute 42 seconds after the probe, which is inside the 5 minute window. The AWS email says so (`OK -> ALARM`, "Threshold Crossed: 1 datapoint [1.0 (13/12/26 19:40:00)]") and arrived at 20:41 Lagos time. It was first noticed on a check about 7 minutes after the probe, which is why it looked late at the time; the email timestamp shows it was not. The alarm had returned to `OK` by 19:47:35 UTC, as its normal one minute window.
- The `pod-exec` alarm did **not** fire, and a second exec (`probe3`) also did not fire it.

**Fix to the alarm and retest.** The `pod-exec` filter only matched the audit verb `create`. It was widened to `create` or `get` (a commonly seen difference: newer `kubectl` opens `exec` over a WebSocket, which the API server can record as `get`). After the filter was applied with a targeted `terraform apply`, another exec was run (`probe4`) and the alarm went to `ALARM` at 2026-12-13 20:11:03 UTC, about 1 to 2 minutes later. The alert email from AWS Notifications (`no-reply@sns.amazonaws.com`) arrived in the same minute: state change `OK -> ALARM`, "Threshold Crossed: 1 datapoint [2.0 (13/12/26 20:10:00)] was greater than or equal to the threshold (1.0)", timestamp 20:11:03 UTC. I did not read the raw audit events to confirm which verb the earlier exec calls carried, so the verb explanation is the most likely cause, supported by the fix working, and is not directly proven.

## Evidence
`docs/screenshots/10-test3-threat/`: `00-baseline-alarms.png`, `01-waf-blocks.png`, `01b-waf-blocks-retest.png`, `02-probe-commands.png`, `03-alarms-in-alarm.png`, `04-alert-email.png` (the `pod-exec` alarm email) and `04b-alert-email-secret-read.png` (the `secret-read` alarm email), both with the account ID blurred, `05-waf-sampled-requests.png`, `05b-waf-rule-labels.png`.

## Findings
1. The detection path works end to end for secret reads and, after the fix, for exec: audit log, metric filter, alarm, SNS topic.
2. A pattern that looks right can silently match nothing. The exec alarm was wrong for the client used, and it only showed up by running a real probe. A detection that has never been tested should be assumed not to work.
3. The `privileged-pod` alarm stayed `OK` because the Pod Security `restricted` policy refused the pod before it existed. This is a preventive control working, and it means that alarm only catches a hostNetwork pod that was actually admitted.
4. The operator's changing public IP locked `kubectl` out of the cluster mid-drill. The access model (one allowed address on a public endpoint) is fragile for a laptop on a mobile network.
5. Both alarms fired and both emails arrived within about 2 minutes of their probes (`secret-read`: 1 min 42 s; `pod-exec`: about 1 to 2 min). The AWS email timestamps are the reliable record, because a manual check of the alarm table can lag behind the real transition.
6. The `terraform plan` shows pending changes unrelated to this drill (9 in-place changes, including the OIDC provider thumbprint). The filter was applied with a targeted apply and the rest was left for later.

## What I would do in production
- **Do not rely on hand-written filters alone.** Turn on GuardDuty EKS Audit Log Monitoring and Runtime Monitoring (documented, not enabled here because the Free plan blocks it), and keep custom alarms for the project's own rules.
- **Unit-test the detections.** Keep sample audit events for each alarm and run them through `aws logs test-metric-filter` in CI, so a pattern that matches nothing fails the build. Match both `create` and `get` for exec, and test with the client versions the team really uses.
- **Test the whole path on a schedule.** Run a harmless probe (an exec into a canary pod) daily from CI and page if no alarm follows, so a silent failure is found by a machine, not on build day.
- **Alert on missing data.** Treat a drop in audit-log volume as an alarm, so a stalled log stream cannot hide an attack.
- **Route alerts properly.** Send alarms to a paging and ticket system with an on-call owner, not one email address, and check delivery.
- **Record request bodies for the sensitive cases.** Raise the audit level for pod creation, or use admission-controller events (Pod Security and Kyverno denials) as the signal for rejected privileged pods.
- **Separate duties.** Ship audit logs to a separate security account that production administrators cannot edit or delete.
- **Fix the access model.** Use a private cluster endpoint with SSO and a bastion or VPN, or a managed access path, instead of one allowed address on a public endpoint.
- **Run a rate-based and response plan.** Pair the WAF with a documented response (who is paged, how to block an address, how to rotate a key).

## Limits to state
- The alarms detect and notify. They do not block anything and cannot see attacks that bypass the API server.
- The probes were run by the cluster owner, so the audit entries show an administrator, not an intruder. That tests the detection path, not a realistic attacker.
- GuardDuty was not used. See `docs/03-decisions-and-tradeoffs.md`.
