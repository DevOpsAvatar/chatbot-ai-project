# Test 5: Kubernetes OOM Crash & GitOps Recovery

**Objective:** Demonstrate the impact of a misconfigured memory limit on a pod, verify environment isolation, and recover via GitOps.

**Execution:**
1. Set the memory limit for `chatbot-dev` to `10Mi` in `k8s/overlays/dev/deployment-patch.yaml`.
2. Pushed the change to `main`.
3. Observed pod status and cluster health.
4. Reverted the memory limit to `128Mi` and pushed the fix.

**Results:**
- **Pod Crash:** The `chatbot-dev` pod immediately entered `CrashLoopBackOff` with an `OOMKilled` (Out of Memory) status.
- **Environment Isolation:** The production environment (`chatbot-prod`) remained completely healthy and unaffected, proving that the environment namespaces are properly isolated.
- **CI/CD Gap:** The GitHub Actions pipeline **passed** successfully. It did not block the deployment based on pod health, indicating a gap in the pipeline's post-deployment validation step.
- **Recovery:** Reverting the memory limit in Git restored the pod to a `Running` state.

**Evidence:**
- `00-dev-fails-prod-rejected.png`: Prod pods healthy while dev is broken.
- `01-crashloop.png`: `kubectl get pods` showing CrashLoopBackOff.
- `02-describe-oom.png`: `kubectl describe pod` showing OOMKilled.
- `03-slack-alert.png` / `04-gmail-alert.png`: (If applicable) Monitoring alerts.
- `05-argocd-degraded.png`: ArgoCD CLI or UI showing dev degraded.
- `06-git-revert.png`: Commit reverting the memory limit.
- `07-healthy.png`: Dev pod running after the fix.