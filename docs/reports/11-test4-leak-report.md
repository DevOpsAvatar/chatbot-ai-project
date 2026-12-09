# Test 4: Credential leak

**Date:** 8 December 2026 (first attempt, 23:25 to 23:39) and 9 December 2026 (re-test, 01:05 to 01:17, West Africa Time)
**Status:** Part A **done**: a random fake key was blocked locally and again in CI. The first attempt, with AWS example keys, was **not** detected. Part B (a leak reaching production) was **not run** because the infrastructure had been destroyed.

## Objective
Prove that a leaked credential is stopped before it reaches production, and that I know how to respond if it is not.

## Attempt 1: AWS example keys (the gate did not fire)
Three commits pushed to `main` (`f583e06`, `a1c3208`, `dbbfb6d`), each containing the AWS documentation example keys, in `app/config.py`, `.env` and `k8s/base/leak-test.yaml`. They were removed in `a62307a`.

The `secrets-scan` job (Gitleaks v8.24.0, `git` mode, full history) **passed** and the pipeline went on to build and push an image.

An earlier draft of this report claimed an in-cluster scanner detected the secret. That was wrong: no in-cluster secret scanner is deployed here, and `kubectl describe secret` does not show plaintext values. No cluster evidence is claimed.

## Diagnosis
- The repo has no `.gitleaks.toml`, so no custom rule was hiding `.env` files.
- `AKIAIOSFODNN7EXAMPLE` and `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` are the dummy keys printed in AWS's documentation. The same scanner, with the same configuration, missed those and caught a random key (attempt 2). That is consistent with Gitleaks ignoring documentation example values. I did not read the rule source to confirm the exact mechanism.
- The keys were public AWS example values, so nothing real was exposed. They remain in Git history and are harmless.

## Attempt 2: random key, Part A (done)
A random 40-character hex value was written to `app/leak.py` on a branch `leak-test`:
```bash
echo "payment_api_key = \"$(openssl rand -hex 20)\"" > app/leak.py
```
**Layer 1, local scan.** `gitleaks dir` reported the finding: rule `generic-api-key`, entropy 3.82, file `app/leak.py`, line 1. It also reported four matches inside `terraform/.terraform/modules/...`, which is a git-ignored third-party module with sample `key_material_base64` values. `dir` mode reads every file on disk, while the pipeline and the hook scan Git content only, so those four never reach CI.

**Layer 2, pre-commit hook.** `git commit` was blocked: `Detect hardcoded secrets...Failed`, exit code 1, one leak found (`01-precommit-block.png`).

**Layer 3, CI.** The hook was bypassed the way a careless developer would, with `git commit --no-verify`, and the branch was pushed and opened as PR #12. In run `48193386159` (1m2s in total) the `secrets-scan` job **failed after 12 seconds**. The other checks passed (tests, iac-scan, SonarQube), and `build-and-release`, `deploy-dev`, `deploy-staging`, `deploy-prod` and `notify` were all **skipped**, so nothing could have been built or deployed (`02-pr-blocked.png`).

**Cleanup.** PR #12 was closed without merging and the branch deleted (`05-fixed.png`). `app/leak.py` never reached `main`.

## Findings
- The control works for a realistic secret, at two points: on the developer's machine and in CI.
- The `--no-verify` bypass shows why the CI gate matters: local hooks are advice, CI is the enforcement.
- A passing security job is not proof that it works. The first test passed for the wrong reason, and only a second test with correct data showed the scanner is sound.
- Branch protection that requires `secrets-scan` to pass before merging would make this a hard block. This repo shows a red check, but the "Merge pull request" button was still available in the PR screenshot, so the gate is not enforced yet. That is a recommended hardening step.

## Part B: leak reaches production (not run)
Needs a running cluster. The plan: push a fake secret to the `deploy` branch bypassing CI, detect it with the `secrets-scan` workflow, **rotate the secret first**, then remove it from the branch. See `docs/02-break-fix-tests.md`.

## If a real secret leaked
1. Revoke or rotate it immediately. A leaked secret stays leaked after deletion.
2. Check CloudTrail and the provider's logs for use of the key.
3. Remove it from Git history if needed, and add a rule or test so the same pattern is caught.

## Evidence
- `11-test4-leak/01-precommit-block.png`: pre-commit hook blocking the commit.
- `11-test4-leak/02-pr-blocked.png`: PR #12 with `secrets-scan` failing and the deploy jobs skipped.
- `11-test4-leak/04-scan-detects.png`: CI result list. *(To be replaced with the log lines showing the Gitleaks finding; see the commands in the chat.)*
- `11-test4-leak/05-fixed.png`: PR #12 closed, working tree clean.
- Not captured: `03-leak-in-cluster.png` (no cluster).
