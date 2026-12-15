# Drill 4: Bad Release, Health Gate & Automatic Rollback

**Date:** 2026-12-14
**Status:** PASS

## Pre-stated Pass Criteria
1. A bad release (OOMKilled) is deployed to production.
2. The CI pipeline health gate detects the failure and halts the release.
3. The pipeline automatically rolls back to the previous healthy version.
4. The site experiences zero downtime (all HTTP 200/401 responses, no 502/503).

## Execution & Findings

### Part A: The Bad Release
- **Action:** The production memory limit was intentionally changed to `10Mi` in `k8s/overlays/prod/deployment-patch.yaml` and merged to `main`.
- **Observation:** Upon deployment, the new pod immediately failed to start due to an Out-Of-Memory (OOM) error and entered a `CrashLoopBackOff`. The two old, healthy pods remained running.
- **Evidence:** not captured in this run. `12-test5-k8s/01-crashloop.png` is from version 1 (9 December), not this drill.

### Part B: The Health Gate & Rollback
- **Observation:** The GitHub Actions `deploy-prod` job ran the "Verify production" step. It polled the application for 600 seconds (10 minutes). Because the new version was crashing, the polling failed and the step turned red.
- **Action:** The pipeline automatically triggered the rollback script (`./scripts/rollback.sh prod`).
- **Result:** ArgoCD reverted the deployment to the previous working revision. The crashing pod was terminated, and the application returned to a Healthy state.
- **Evidence:** `docs/screenshots/12-test5-k8s/01-pipeline-red-verify.png`, `04-rollback-step.png`, and `06-argocd-restored.png`

### Part C: Zero Downtime Proof
- **Observation:** A continuous `curl` loop was run against the `/api/me` endpoint during the entire crash and rollback process.
- **Result:** Out of 685 total requests, all returned `HTTP 401 Unauthorized`. There were zero `502 Bad Gateway` or `503 Service Unavailable` errors, proving the old pods handled all traffic seamlessly while the new pods crashed and rolled back.
- **Evidence:** `docs/screenshots/12-test5-k8s/05-site-never-down.png`

## Conclusion
**PASS.** The Kubernetes deployment successfully isolated the crashing pod, and the CI/CD pipeline correctly detected the unhealthy state and automatically rolled back the production environment without any user-facing downtime.
