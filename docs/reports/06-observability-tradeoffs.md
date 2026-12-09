# Observability: Logging Tradeoffs & Mitigation Strategy

**Date:** December 8, 2026
**Environment:** Production (`chatbot-prod`)
**Focus:** CloudWatch Logging & Pod Security Standards (PSS)

> **Correction (9 December 2026).** The explanation below was written during the build and has not been verified. As far as I know, the injection annotations that were disabled belong to the add-on's application auto-instrumentation (tracing), not to log collection, which the add-on does with its own agent and Fluent Bit pods in the `amazon-cloudwatch` namespace. So disabling the annotations is unlikely to be why the log groups were empty. `storedBytes` is also a lagging figure and can read 0 shortly after logs start flowing. What the screenshots show is that the application writes logs and `kubectl logs` reads them (`03-pod-logs-kubectl.png`). Whether the application logs reached CloudWatch was **not verified**; the cause is unknown. The security-versus-observability trade-off in section 3 should be read as a hypothesis.

## Executive Summary
During Stage 7 (Observability), I verified the application's logging and monitoring capabilities. While Prometheus and Grafana were successfully scraping metrics, I discovered that CloudWatch log groups were created but empty (`storedBytes: 0`). This report documents the root cause, the tradeoff made to maintain a strict security posture, and the enterprise mitigation strategy.

## 1. The Symptom
Running `aws logs describe-log-groups --log-group-name-prefix "/aws/containerinsights/chatbot-ai"` confirmed the existence of the `application`, `dataplane`, and `host` log groups. However, `storedBytes` was `0` across all groups, meaning logs were not being shipped.

## 2. Root Cause Analysis
The Amazon CloudWatch Observability add-on relies on an OpenTelemetry (OTel) auto-injector sidecar to capture container stdout and ship it to CloudWatch. 

In Stage 5, to comply with the `restricted` Pod Security Standard (PSS) enforced on our namespaces, I explicitly disabled the OTel injection annotations (`instrumentation.opentelemetry.io/inject-*: "false"`) on the application deployments. 
*   **Result of the fix:** Pods successfully scheduled, security policy was maintained, Prometheus metrics worked.
*   **Unintended side effect:** Because the sidecar was disabled, the add-on lost its log-collection agent, resulting in empty CloudWatch log groups.

## 3. The Tradeoff: Security vs. Observability
- **Security (Won):** We maintained the `restricted` PSS enforcement, preventing privileged containers and privilege escalation in the cluster.
- **Observability (Degraded):** We lost native, agent-based log shipping to CloudWatch for the application pods.

## 4. Enterprise Mitigation Strategy
In a real-world production scenario, dropping logs is unacceptable. To resolve this, a DevOps engineer would implement one of the following:

1.  **Dedicated Logging Sidecar:** Deploy a dedicated Fluent Bit sidecar container configured to tail the application's log directory and push to CloudWatch via its own IAM role, independent of the OTel injector.
2.  **DaemonSet Log Collection:** Deploy Fluent Bit as a `DaemonSet` across the cluster. This scrapes `/var/log/containers/*.log` from the node level (requiring a privileged container, which is allowed in `kube-system` but not in `chatbot-prod`).
3.  **Application-Level Logging:** Refactor the Python app to use `watchtower` or `aws-lambda-powertools` to push logs directly to CloudWatch via the AWS SDK from within the container, bypassing the sidecar entirely.

## 5. Summary
> *"I identified a conflict between the AWS CloudWatch Observability auto-injector and Kubernetes Pod Security Standards. I prioritized security by disabling the injector, which caused a loss of log shipping. I diagnosed this using the AWS CLI, documented the tradeoff, and proposed a DaemonSet-based Fluent Bit architecture as the enterprise-grade mitigation."*