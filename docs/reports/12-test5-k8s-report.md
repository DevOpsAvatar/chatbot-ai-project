# Test 5: Kubernetes production debugging (memory limit, OOMKilled)

**Date:** 8 December 2026, 23:42 to 23:56 (from commits `093d0f8` and `3feff02`)
**Scope:** `chatbot-dev` only. The fault was deliberately injected in the dev overlay so production was never at risk.

## Objective
Show how a bad resource setting reaches a pod through Git, how it is detected and diagnosed, and how it is recovered through Git without touching the cluster by hand.

## 1. Break
Set the memory request and limit of the dev deployment to `10Mi` in `k8s/overlays/dev/deployment-patch.yaml` and pushed to `main` (commit `093d0f8`). The pipeline rendered the change into `rendered/dev` on the `deploy` branch and ArgoCD applied it.

## 2. Detect
The `chatbot-dev` pod entered `CrashLoopBackOff` shortly after the sync (`01-crashloop.png`).

## 3. Diagnose
Commands used to find the cause:
```bash
kubectl -n chatbot-dev get pods
kubectl -n chatbot-dev describe pod <pod>      # Last State: Terminated, Reason: OOMKilled, Exit Code: 137
kubectl -n chatbot-dev logs <pod> --previous
```
Root cause: a 10Mi limit is far below what the Python process needs to start, so the kernel killed the container. [CONFIRM from your terminal: the describe output showed `OOMKilled` / exit code 137. If it did not, replace this line with what it actually showed.]

## 4. Fix (through Git, not kubectl)
Changed the limit back and pushed (commit `3feff02`). ArgoCD synced the new manifest and the pod returned to `Running`. No `kubectl edit` was used, so ArgoCD self-heal never fought the fix.

## 5. Findings
- **The pipeline stayed green** while the application was crash-looping. The deploy jobs only write manifests to the `deploy` branch, so they cannot know whether pods become healthy. Detection depends on ArgoCD health and alerts, not on the pipeline.
- **Blast radius was one environment.** The change lived in the dev overlay, so staging and prod rendered from different overlays and did not receive it. [CONFIRM: say that prod stayed healthy only if you saw it. No screenshot of prod exists in the repo yet.]
- **The "restore" is not an exact restore.** The original dev pod used the base values (request 128Mi, limit 256Mi). The fix commit set both request and limit to `128Mi`, so dev now has a lower limit than before. Removing the override from the dev patch returns dev to the base values.

## 6. Prevention
- Pod-level `requests` and `limits` set from measured usage (k6 plus `kubectl top`), reviewed in pull requests.
- A `LimitRange` per namespace so no pod can be created with an absurdly low limit.
- An alert on `kube_pod_container_status_last_terminated_reason{reason="OOMKilled"}` and on restart count, routed to Slack and Gmail.
- A post-deploy check in the pipeline (`argocd app wait --health` or `kubectl rollout status`) so a crash-looping rollout fails the run.

## Evidence
Only one screenshot was captured for this test.
- `01-crashloop.png`: `kubectl get pods` showing `CrashLoopBackOff`.

Not captured: the `describe` output, any alert, the ArgoCD Degraded view, the revert, and the healthy pod after the fix. The infrastructure was destroyed before they could be added, so the diagnosis and recovery steps above are written from the commit history and the terminal session, not from screenshots.
