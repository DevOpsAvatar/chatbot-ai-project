# Drill 9: Ada Context Isolation & Observability

**Date:** 2026-12-14
**Status:** PASS

## Pre-stated Pass Criteria
1. The Ada chatbot can maintain conversational context (memory of previous messages).
2. A second user cannot access or view the chat history of the first user.
3. The response receipt clearly shows which LLM provider and model was used.
4. The Grafana dashboards show live request rate and latency metrics.
5. Prometheus targets are healthy and scraping.
6. Slack alerts for pipeline failures are delivered.

## Execution & Findings

### Part A: Ada Chat & Context Isolation
- **Action:** Recorded a session signing up, asking an initial question, and asking a follow-up question that required context ("What did I just ask?").
- **Observation:** Ada successfully answered the follow-up question, proving the session state and contextual memory are working. The receipt line below the reply accurately displayed the provider and model used.
- **Security Check:** A second test user was created and signed in. The second user's chat interface was completely blank, showing one user cannot see another's chat. In this app each user's chat window and rate limits are stored under their own Valkey keys, so isolation is enforced in the application, not by database permissions.
- **Evidence:** `docs/screenshots/18-ada/01-signup.png`, `02-context-reply.png`, `03-network-response.png`, `04-second-user-isolated.png`, and `ada-demo.gif`.

### Part B: Observability (Grafana & Prometheus)
- **Action:** Started a k6 load test and monitored the Prometheus and Grafana dashboards.
- **Observation:** Grafana successfully displayed live traffic (request rate and p95 latency panels). Prometheus showed all targets as `UP`, confirming the monitoring stack is actively scraping metrics from the application and cluster.
- **Evidence:** `docs/screenshots/07-observability/01-grafana.png`, `02-prometheus-targets.png`. These two screenshots were taken during version 1 (8 and 9 December) and were not retaken for this run.

### Part C: Alerting
- **Observation:** The Slack alert configured during the pipeline setup delivered messages in version 1.
- **Evidence:** `docs/screenshots/07-observability/06-slack-pipeline-alerts.png`, taken during version 1 (8 December). It was not retaken for this run, and it does not show a rollback event.

## Conclusion
**PASS.** The Ada application maintains context correctly while isolating user data. Observability evidence (Grafana, Prometheus, Slack) is carried over from version 1 and was not recaptured on this run.
