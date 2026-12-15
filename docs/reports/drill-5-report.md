# Drill 5: Unsigned Image Refused (Kyverno & Image Signatures)

**Date:** 2026-12-14
**Status:** PASS (with findings)

## Pre-stated Pass Criteria
1. An unsigned image is refused by Kyverno.
2. A properly signed image is admitted successfully.

## Execution & Findings

This drill revealed three distinct layers of admission control in the cluster. The standard `kubectl run` command from the guide failed twice before successfully triggering the Kyverno signature policy.

### Finding 1: Kyverno API Migration & Namespace Scoping
- **Observation:** The policy `verify-signed-images` is not a `ClusterPolicy` (the old API) but an `ImageValidatingPolicy` (the new Kyverno v1.12+ API). 
- **Impact:** The policy is already set to `validationActions: ["Deny"]` by default, but its `matchConstraints` restrict it specifically to the `chatbot-dev`, `chatbot-staging`, and `chatbot-prod` namespaces. Testing in the `default` namespace bypassed the policy entirely.
- **Resolution:** All tests must be run in the `chatbot-dev` namespace.

### Finding 2: Pod Security Standards (PSS) Blocked the Pod
- **Observation:** Running `kubectl run` in `chatbot-dev` resulted in a `Forbidden` error: `violates PodSecurity "restricted:latest"`.
- **Impact:** The namespace enforces the restricted PSS profile. A basic `kubectl run` creates a pod that violates this (missing `runAsNonRoot`, unrestricted capabilities, etc.), so the PodSecurity admission controller blocked it before Kyverno could evaluate it.
- **Resolution:** Added `securityContext` overrides via JSON to satisfy the PSS restricted profile.

### Finding 3: ResourceQuota Blocked the Pod
- **Observation:** After fixing PSS, the pod was blocked again: `failed quota: limits: must specify limits.memory...`.
- **Impact:** The namespace has a ResourceQuota. Pods cannot be created without explicit CPU and memory requests/limits.
- **Resolution:** Added `resources.requests` and `resources.limits` to the JSON overrides.

## Final Working Commands & Evidence

With all three layers addressed, the drill proceeded as expected.

### 1. The Unsigned Test (Expected Denial)
```bash
kubectl run unsigned-test \
  --image=074498783051.dkr.ecr.us-east-1.amazonaws.com/chatbot-ai:unsigned-fake-tag \
  -n chatbot-dev \
  --overrides='{"spec":{"securityContext":{"runAsNonRoot":true,"seccompProfile":{"type":"RuntimeDefault"}},"containers":[{"name":"unsigned-test","image":"074498783051.dkr.ecr.us-east-1.amazonaws.com/chatbot-ai:unsigned-fake-tag","securityContext":{"allowPrivilegeEscalation":false,"capabilities":{"drop":["ALL"]}},"resources":{"requests":{"cpu":"100m","memory":"128Mi"},"limits":{"cpu":"200m","memory":"256Mi"}}}]}}'
EOF
