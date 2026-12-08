# Incident Report: Production Deployment Failure & GitOps Resolution

**Date:** December 6, 2026
**Environment:** Production (`chatbot-prod`)
**Status:** Resolved
**Trigger:** Automated GitOps sync via ArgoCD following manual pipeline approval.

## Executive Summary
During the initial deployment to the Production environment (Stage 5), the CI/CD pipeline successfully built and tested the image, and ArgoCD synced the manifests. However, the application pods failed to schedule. This triggered a critical `ChatbotUnavailable` alert via Prometheus/Alertmanager to Slack and Gmail. The incident was resolved declaratively via Git, proving the effectiveness of the GitOps self-healing architecture and the observability stack.

## 1. The Symptom
- The `deploy-prod` GitHub Actions job was manually approved.
- ArgoCD successfully applied the manifests, but `chatbot-prod` immediately turned **Degraded**.
- `kubectl get pods -n chatbot-prod` returned **No resources found**.
- Within 2 minutes, Prometheus fired a `ChatbotUnavailable` alert. Notifications were successfully routed to Slack (`#alerts`) and Gmail.

## 2. Root Cause Analysis
Investigation via `kubectl describe replicaset` revealed an admission controller rejection. The EKS CloudWatch Observability add-on was injecting an OpenTelemetry sidecar (`opentelemetry-auto-instrumentation-java`) into the application pods. 

Because the `chatbot-prod` namespace enforces the **`restricted` Pod Security Standard (PSS)**, the sidecar was rejected for missing `allowPrivilegeEscalation=false` and `capabilities.drop=["ALL"]`. (Note: This same issue was previously identified and fixed in dev/staging, but the production Kustomize overlay had not yet been patched).

## 3. The Resolution (GitOps Workflow)
Instead of manually patching the cluster (which would violate GitOps principles and be reverted by ArgoCD self-heal), the fix was applied at the source of truth:
1. Updated `k8s/overlays/prod/deployment-patch.yaml` to explicitly override the CloudWatch injection annotations (`instrumentation.opentelemetry.io/inject-*: "false"`).
2. Committed and pushed the fix to `main`.
3. The CI/CD pipeline re-ran, passing all security and unit tests.
4. The `deploy-prod` gate was approved again. 
5. ArgoCD synced the new configuration, the pod scheduled successfully, and Prometheus automatically sent the `[RESOLVED]` alert.

## 4. Recruiter/Interview Talking Points
- **Incident Response:** Demonstrated ability to triage production outages using `kubectl`, interpret Prometheus alerts, and analyze admission controller logs.
- **GitOps Principles:** Resolved the incident by updating the Git repository, relying on ArgoCD to self-heal, rather than making manual out-of-band changes.
- **Observability:** Proved the end-to-end alerting pipeline (Prometheus -> Alertmanager -> Slack/Gmail) works flawlessly for both FIRING and RESOLVED states.
- **Kubernetes Security:** Identified a real-world conflict between AWS CloudWatch Observability auto-injection and Pod Security Standards (PSS) `restricted` enforcement.