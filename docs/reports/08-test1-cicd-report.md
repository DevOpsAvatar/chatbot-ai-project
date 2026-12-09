# Test 1: CI/CD Pipeline Failure Block

**Objective:** Prove that a failing unit test in the CI pipeline successfully blocks deployment to production, keeping the live site unaffected.

**Execution:**
1. Intentionally modified `app/tests/test_main.py` in `test_health()` to assert `status_code == 500` instead of `200`.
2. Committed and pushed the change to `main`.
3. Observed the GitHub Actions pipeline run.

**Results:**
- The `test` job in GitHub Actions failed immediately with `AssertionError: assert 200 == 500` (the app returned 200; the deliberately wrong test expected 500).
- The pipeline halted, and the `build-and-release`, `deploy-dev`, `deploy-staging`, and `deploy-prod` jobs were skipped.
- A Slack notification was sent to `#alerts` indicating pipeline failure.
- The production application (via CloudFront) remained online and fully functional, as the bad image was never built or deployed.
- Upon reverting the test assertion and pushing the fix, the pipeline returned to a green state.

**Evidence:**
- `01-failed-run.png`: GitHub Actions summary showing the red failed run.
- `02-error-log.png`: Pytest error log showing the failed assertion.
- `03-slack-failed.png`: Slack alert notification.
- `04-site-still-up.png`: Live CloudFront site working during the failure.
- `05-green-again.png`: Green pipeline after the fix.