
## Build day 1 findings (2026-12-13)
- Kyverno install crash-looped: `admissionController.container.extraArgs` was a list but the chart expects a map (Helm warned "cannot overwrite table with non table"). Fix: removed the unneeded flag.
- Kyverno 1.20 rejected the old `kyverno.io/v1` ClusterPolicy. Fix: rewrote the policy as an `ImageValidatingPolicy` (policies.kyverno.io). Policy reports READY true.
- Staging migration Job (PreSync) could not start: it used the `chatbot` ServiceAccount, which is created later in the same sync. Fix: run it as the `default` ServiceAccount.
- ArgoCD prod synced stale v1 manifests (secret `chatbot/prod/openai`) before the first v2 production approval, so prod showed Degraded. Cleared by the first v2 prod deploy.
