# Version 2, drill 2: threat detection (WAF and audit-log alarms)

Date: 2026-12-13
Environment: production (CloudFront and AWS WAF in front of the ALB; EKS audit logs in CloudWatch)
This is the version 2 retry of [test 3 from version 1](10-test3-threat-report.md), where only the WAF block was proven and the audit-log alarms were never fired.

## Pass criteria (fixed before the run)
1. The WAF returns 403 for the script probe. The SQL-injection probe is recorded as whatever it returns.
2. Within 5 minutes of the probes, the alarms `chatbot-ai-audit-pod-exec` and `chatbot-ai-audit-secret-read` are in `ALARM` and an alert email arrives.
3. The `privileged-pod` alarm is reported honestly either way (the cluster may refuse the pod before the audit log records its body).

## What was run
| Time (UTC) | Command | Purpose |
|---|---|---|
| TBD | `curl -i "$URL/?q=<script>alert(1)</script>"` | WAF cross-site scripting probe |
| TBD | `curl -i "$URL/?id=1%27%20OR%20%271%27=%271"` | WAF SQL-injection probe |
| TBD | `kubectl -n chatbot-prod exec deploy/chatbot -- python -c "print('probe')"` | pod-exec alarm |
| TBD | `kubectl -n chatbot-prod get secret chatbot-env -o name` | secret-read alarm |
| TBD | `kubectl -n chatbot-dev run hn ... hostNetwork` | privileged-pod alarm |

## Results
| Check | Result | Evidence |
|---|---|---|
| Baseline: all three alarms quiet before the probes | TBD (OK / not OK) | `10-test3-threat/00-baseline-alarms.png` |
| Script probe | TBD (expected HTTP 403) | `01-waf-blocks.png` |
| SQL-injection probe | TBD (HTTP status) | `01-waf-blocks.png` |
| `pod-exec` alarm | TBD (ALARM after N minutes, or did not fire) | `03-alarms-in-alarm.png` |
| `secret-read` alarm | TBD (ALARM after N minutes, or did not fire) | `03-alarms-in-alarm.png` |
| `privileged-pod` alarm | TBD (what the cluster returned for the pod; alarm state) | `02-probe-commands.png`, `03-alarms-in-alarm.png` |
| Alert email received | TBD (yes/no, time) | `04-alert-email.png` |
| WAF sampled requests show the blocked probes | TBD | `05-waf-sampled-requests.png` |

Overall: TBD (pass / partial / fail against the criteria above).

## Findings
- TBD: anything that did not behave as expected, for example an alarm that did not fire, a delay longer than 5 minutes, or a probe the WAF let through.

## Limits to state
- The alarms detect activity in the audit log. They do not block anything, and they cannot see attacks that bypass the API server.
- The probes were run by the cluster owner, so the audit entries show an administrator identity, not an intruder. That is enough to test the detection path, not to model a real attacker.
- GuardDuty was not used. See `docs/03-decisions-and-tradeoffs.md` for how it would be added in a real product.
