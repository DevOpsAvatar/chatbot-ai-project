# Version 2, drill 8: do application logs reach CloudWatch?

Date: 2026-12-13
Environment: production, EKS cluster `chatbot-ai`, Container Insights (CloudWatch agent and Fluent Bit)
Version 1 never confirmed that application logs were delivered ([observability report](06-observability-tradeoffs.md)). This drill checks it end to end.

## Pass criterion (fixed before the run)
`./scripts/verify-logs.sh "$URL"` finds its unique request id in the cluster's application log group within 3 minutes.

## What was run
1. Confirmed the logging pods were running: `kubectl -n amazon-cloudwatch get pods`.
2. `date -u +%T` gave 21:14:53 UTC, then `./scripts/verify-logs.sh "$URL"`. The script sends one request to the public CloudFront URL with a header `X-Request-Id: verify-1797196493-1329`, lists the cluster's log groups, then searches `/aws/containerinsights/chatbot-ai/application` for that id every 10 seconds for up to 3 minutes.

## Result: **Pass**
- The logging pods were healthy: the CloudWatch observability controller, two `cloudwatch-agent` pods and two `fluent-bit` pods, all `Running` with 0 restarts (`03-cloudwatch-agent-pods.png`).
- The cluster has four log groups: `application`, `dataplane`, `host` and `performance`.
- The script printed `FOUND` on its first search, with no "not there yet" retries, so delivery was well inside the 3 minute limit. The matching record is the application's own log line, `INFO request id=verify-1797196493-1329 method=GET path=/api/config status=200 ms=0`, with time 2026-12-13 21:14:54 UTC, only a second after the request was sent (`04b-log-delivery.png`).
- Fluent Bit attached the Kubernetes details to the record: pod `chatbot-7bc96bcf59-q6f9k`, namespace `chatbot-prod`, container `chatbot`, and the image tag of the running release (`70d2035…`). So a log line can be tied to the exact pod and release that produced it.

This proves the full path: request at the public edge, to the app, to stdout, to Fluent Bit, to CloudWatch Logs, searchable by a request id the caller chose.

## Observations
- The script printed many `None` lines before the match. These are empty result pages from `filter-log-events` scanning a large log group; the event was found on a later page. It is cosmetic, but it is also the same behaviour that made some earlier audit-log searches look empty. When a search returns nothing, read the stream directly (`get-log-events`) before concluding the data is missing.
- The exact delivery delay was not measured. The result only shows it was shorter than the first search took to complete. A fine-grained measure would need a timestamp on the record's ingestion time compared with the event time.
- The log line carries the request id, method, path, status and duration, but no user identity. That is deliberate: it keeps personal data out of the logs.

## Limits to state
- One request was tested, on one path (`/api/config`), in production only. It does not show that every pod's logs are delivered, or that logs survive a node loss (drill 1 moved pods, and this was not checked afterwards).
- The check relies on the app logging the `X-Request-Id` header. A request without that header is logged with `-` as its id.
- Log retention and cost were not examined here. Container Insights log groups keep data until a retention is set.

## What I would do in production
- Run this check on a schedule (a canary that sends a unique id and searches for it) and alert if it is not found, so a stalled logging agent is noticed within minutes.
- Set retention on every log group and watch Container Insights ingestion cost.
- Use a structured (JSON) application log with the request id and trace id as fields, and build dashboards and alarms from those fields.
- Ship logs to a separate account for retention and tamper resistance.

## Evidence
`docs/screenshots/07-observability/`: `03-cloudwatch-agent-pods.png`, `04b-log-delivery.png` (account ID blurred).
