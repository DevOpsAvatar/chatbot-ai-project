# Test 5: Kubernetes production debugging (memory limit, OOMKilled)

**Date:** 8 December 2026, 23:42 to 23:56 (from commits `093d0f8` and `3feff02`)
**Scope:** `chatbot-dev` only. The fault was injected in the dev overlay on purpose, so production was never at risk.

## Objective
Show how a bad resource setting reaches a pod through Git, how it is detected and diagnosed, and how it is recovered through Git without touching the cluster by hand.

## 1. Break
Set the memory request and limit of the dev deployment to `10Mi` in `k8s/overlays/dev/deployment-patch.yaml` and pushed to `main` (commit `093d0f8`). The pipeline rendered the change to `rendered/dev` on the `deploy` branch and ArgoCD applied it.

## 2. Detect
`kubectl get pods -n chatbot-dev` showed two pods (`01-crashloop.png`):
- the **old** pod, `Running`, 0 restarts, age 6m24s;
- the **new** pod, `CrashLoopBackOff`, 3 restarts, age 51s.

Kubernetes' rolling update kept the previous version serving while the new one crash-looped, so the dev service stayed available during the bad rollout.

## 3. Diagnose
Commands for finding the cause:
```bash
kubectl -n chatbot-dev get pods
kubectl -n chatbot-dev describe pod <new-pod>      # Last State, Reason, Exit Code
kubectl -n chatbot-dev logs <new-pod> --previous
```
A limit of 10Mi is far below what the Python process needs to start, so the kernel kills the container. The `describe` output was not captured, so `OOMKilled` / exit code 137 is the expected result and not a recorded one.

## 4. Fix (through Git, not kubectl)
Reverted the setting and pushed (commit `3feff02`); ArgoCD synced and the new pod became healthy. No `kubectl edit` was used, so ArgoCD self-heal never fought the fix. The fix commit set request and limit to `128Mi`. The original dev values came from the base manifest (request 128Mi, limit 256Mi), so a follow-up commit removed the dev override to return to the base values.

## 5. Findings
- **The pipeline stayed green** while the application was crash-looping. The deploy jobs only write manifests to the `deploy` branch, so they cannot know whether pods become healthy.
- **The rolling update protected availability.** The bad version never replaced the good pod.
- **The change was scoped to dev** by the overlay structure. Production health was not captured on screen during this run, so it is not claimed as proven.

## 6. Prevention
- Set `requests` and `limits` from measured usage (k6 plus `kubectl top`) and review them in pull requests.
- A `LimitRange` per namespace so no pod can be created with an absurdly low limit.
- An alert on `kube_pod_container_status_last_terminated_reason{reason="OOMKilled"}` and on restart count, routed to Slack and Gmail.
- A post-deploy check in the pipeline (`argocd app wait --health` or `kubectl rollout status`) so a crash-looping rollout fails the run.

## Evidence
- `12-test5-k8s/01-crashloop.png`: old pod Running next to the new CrashLoopBackOff pod.

Not captured: the `describe` output, any alert, the ArgoCD Degraded view, the revert, and the healthy pod after the fix. The infrastructure was destroyed before they could be added, so those steps are written from the commit history and the terminal session.
