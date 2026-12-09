# Test 4: Credential leak

**Date:** 8 December 2026, 23:25 to 23:39 (commits `f583e06` to `f0d123a`)
**Status:** Part A found a gap and its likely cause; **the re-run with a random key is still to be done**. Part B (leak reaching production) was **not run**.

## Objective
Prove that a leaked credential is stopped before it reaches production, and that I know how to respond if it is not.

## What was done
Three commits pushed to `main`, each containing the AWS documentation example keys:
- `app/config.py` (`aws_access_key_id = AKIAIOSFODNN7EXAMPLE`, plus the example secret key)
- `.env` with the same two values
- `k8s/base/leak-test.yaml`, a Kubernetes `Secret` with the same values

They were removed again in commit `a62307a`.

## Result: the pipeline did not fail
The `secrets-scan` job (Gitleaks v8.24.0, `git` mode, full history) **passed**, and the pipeline went on to build and push an image. A pipeline that cannot see a leak looks like a serious gap, so it was investigated.

## Diagnosis
- The repo has **no** `.gitleaks.toml`, so no custom rule is hiding `.env` files.
- `AKIAIOSFODNN7EXAMPLE` and `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` are the dummy keys printed in AWS's own documentation. As far as I know, Gitleaks deliberately ignores values containing "EXAMPLE", so they are never reported.
- Most likely explanation: **the scanner worked as designed and the test data was the problem.** This is to be confirmed by repeating the test with a random value.

The keys were public AWS example values, so nothing real was exposed. They remain in the Git history and are harmless.

## Earlier claims removed
An earlier draft of this report said an in-cluster scanner detected the secret. That was wrong: no in-cluster secret scanner is deployed in this project, and `kubectl describe secret` does not show plaintext values. No cluster evidence is claimed here.

## Part A, repeat with a random key (free, needs only GitHub)
```bash
git checkout -b leak-test
echo "payment_api_key = \"$(openssl rand -hex 20)\"" > app/leak.py
docker run --rm -v "$PWD:/repo" ghcr.io/gitleaks/gitleaks:v8.24.0 dir /repo --redact --verbose   # should report a finding
git add app/leak.py && git commit -m "leak drill"            # pre-commit should block it
git commit --no-verify -m "leak drill" && git push -u origin leak-test
gh pr create --fill                                          # secrets-scan should fail
gh pr close leak-test --delete-branch && git checkout main && git branch -D leak-test
```
Add the screenshots and the result here when done.

## Part B, leak reaches production (not run)
Needs a running cluster. The plan: push a fake secret to the `deploy` branch bypassing CI, detect it with the scheduled `secrets-scan`, rotate the secret first, then remove it from Git. Written in `docs/02-break-fix-tests.md`.

## Lessons
- Never use the AWS documentation example keys to test a scanner; use random values in the real format.
- A passing security job is not proof that it works. Test the control with data you know it should catch.
- A leaked secret is revoked or rotated first; deleting it from Git does not un-leak it.

## Evidence
None captured for this test yet. Planned: `11-test4-leak/01-precommit-block.png`, `02-pr-blocked.png`, `04-scan-detects.png`, `05-fixed.png`.
