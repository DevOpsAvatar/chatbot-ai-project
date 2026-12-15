# Drill 3: Leaked Key & Zero-Downtime Rotation

**Date:** 2026-12-14
**Status:** PASS (with findings)

## Pre-stated Pass Criteria
1. A leaked secret in a PR is caught by the CI `secrets-scan` and blocks the merge.
2. Rotating the API key in AWS Secrets Manager updates the production application without downtime.
3. The old (revoked) key returns a 401 Unauthorized error.

## Execution & Findings

### Part A: The Leaked Key (CI Security Gate)
- **Finding 1 (Scanner Entropy):** The initial test used a dummy key (`gsk_xxxxxxxx...`). The CI `secrets-scan` (Gitleaks) *passed*, meaning it ignored the string. This is expected behaviour; secret scanners use entropy analysis to ignore placeholders.
- **Finding 2 (Successful Detection):** Re-running the test with a high-entropy realistic key (`gsk_9aB3cD...`) successfully triggered the `secrets-scan` CI job, which failed the pipeline and blocked the PR from merging. 
- **Resolution:** The PR was closed and deleted without merging. This proves the CI security gate works as intended.

### Part B: Zero-Downtime Key Rotation
- **Observation:** The `ExternalSecret` (`chatbot-env`) is configured with a `1m` refresh interval. After updating the Groq key in AWS Secrets Manager, the ESO synced the new secret within 24 seconds (`STATUS: SecretSynced`).
- **Action:** A manual rollout (`kubectl rollout restart deployment chatbot`) was triggered to force the pods to pick up the new environment variable immediately.
- **Uptime Evidence:** A continuous `curl` loop hitting `/api/ready` during the rollout recorded only `200 OK` responses. Production did not drop a single request during the pod rotation.

### Part C: Revocation Proof
- **Observation:** The old Groq key was deleted from the provider console.
- **Verification:** A direct API call using the old key returned `HTTP 401 Unauthorized`.
- **Application Check:** The production Ada chatbot continued to function normally using the new key.

## Evidence Collected
- `docs/screenshots/11-test4-leak/06-pr-merge-blocked.png` (CI failure blocking merge)
- `docs/screenshots/11-test4-leak/08-secret-rotated.png` (ExternalSecret synced / Pods rolling)
- `docs/screenshots/11-test4-leak/09-old-key-401.png` (Old key rejected by provider)
- `docs/screenshots/11-test4-leak/10-ada-after-rotating.png` (Ada working with new key)

## Conclusion
**PASS.** The CI pipeline successfully blocks leaked keys. The External Secrets Operator successfully rotated the production key with zero downtime, and the old key was successfully revoked.
