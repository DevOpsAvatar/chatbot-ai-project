# Drill 7: database permissions, and a failure only staging can catch

**Date:** 13 December 2026 (break commit `eefa58c` at 22:50, revert commit `12d8f0a` at 23:31, both +01:00)
**Scope:** staging only. The fault was injected in `k8s/overlays/staging/networkpolicy.yaml`. Dev has no database, so it could not notice. Production was never promoted with the broken change.

## Objective and pass criteria
Written before the drill (from `docs/09-v2-build-day.md`) and not edited afterwards.
- **(a)** From a running staging pod, the application login can read and write messages, but `DROP TABLE`, `CREATE TABLE` and `UPDATE users` are refused.
- **(b)** A change that is harmless in dev breaks in staging, and production is never promoted.

## Result
| Criterion | Result |
|---|---|
| (a) application login is limited to rows | **Pass** (section 1) |
| (b) staging catches the fault, production is not promoted | Passed, with two honest limits (sections 3 and 4) |

The revert also exposed two bugs in the production deploy job. They are described in section 6 and are fixed.

## 1. Part (a): what the application login may do
The application connects as a limited database role (rows only). Schema changes are done by the migration Job with the admin login. From the running staging pod:
```bash
kubectl -n chatbot-staging exec -i deploy/chatbot -- python - <<'PY'
import os, psycopg
c = psycopg.connect(host=os.environ["DB_HOST"], user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"], dbname="chatbot", sslmode="require")
for sql in ["SELECT count(*) FROM messages", "DROP TABLE messages", "CREATE TABLE evil (id int)", "UPDATE users SET name = 'x'"]:
    try:
        c.execute(sql); print("ALLOWED :", sql)
    except Exception as e:
        print("REFUSED :", sql, "->", type(e).__name__); c.rollback()
PY
```
Output (run after staging was healthy again; the post-deploy smoke job lines are included because that job signs in, chats and saves a message, which exercises write access through the application itself):
```
21:41:28   (UTC, from the screenshot)
ALLOWED : SELECT count(*) FROM messages
REFUSED : DROP TABLE messages -> InsufficientPrivilege
REFUSED : CREATE TABLE evil (id int) -> InsufficientPrivilege
REFUSED : UPDATE users SET name = 'x' -> InsufficientPrivilege
```
Transcribed from `17-staging-data/01-role-privileges.png`. The check ran against the running staging pod `chatbot-54f85796d9-69g6z`. It shows the read allowed and the three schema or user-table changes refused. It does not show that the application can write messages; that is exercised by the smoke Job (sign-in, chat, save).
Nothing is committed by this check: the connection is closed without a commit, so even an unexpected `ALLOWED` would have been rolled back.

## 2. Part (b): break
Changed the database egress port in the staging network policy from `5432` to `5433` and merged it through pull request #21 (commit `eefa58c`, "test: break staging database port (drill 7)"). The pull request checks (`secrets-scan`, `test`, `iac-scan`) were green, because none of them can see staging. Dev deployed normally, since it has no database.

## 3. Detect
- **Migration Job:** `chatbot-migrate` completed in 3 seconds. It has its own network policy, which still allowed port 5432, so a passing migration did not prove the application could reach the database.
- **Smoke Job (post-sync hook):** `chatbot-smoke` printed `waiting: http=503 ... status=degraded` repeatedly, then:
  `SMOKE FAILED: version eefa58c... was not serving healthy within 150s; last answer: {'status': 'degraded', ... 'database': {'kind': 'postgres', 'ok': False}, 'cache': {'kind': 'valkey', 'ok': True}, 'llm': ['groq', 'gemini']}`
- **ArgoCD:** the sync operation ended `Failed`: "one or more synchronization tasks completed unsuccessfully (retried 5 times)". While the hook was still running, `kubectl get applications` showed `Synced / Healthy` for all three apps. That table does not include the hook result, so the failure has to be read from the operation state (`.status.operationState.phase`), not from the table.
- **Diagnosis:** `database: ok False` with `cache: ok True` points at the database rule specifically. The live policy confirmed it: `[{"port":5433,"protocol":"TCP"},{"port":6379,"protocol":"TCP"}]`.

## 4. Production was not promoted
The production approval was rejected in GitHub and the run ended red, so `deploy-prod` did not promote the broken change. Production showed `Synced / Healthy` in the ArgoCD listings taken during the failure.

Honest limit: the pipeline cannot see staging's result (it holds no cluster credentials). The gate worked because a person read ArgoCD and rejected the approval, not because anything stopped it automatically. Later in this drill the production approval for the revert run was given before staging had been confirmed healthy, which shows the same limit from the other side.

## 5. Fix (through Git)
Reverted the change in pull request #22 (commit `12d8f0a`), restoring port `5432`.
- The first merge attempt was refused ("the base branch policy prohibits the merge") because the required checks had not reported yet. Branch protection applies to administrators too, so waiting was the only option.
- The required checks passed: `secrets-scan` 8 s, `iac-scan` 15 s, `test` 1 m 19 s, SonarCloud 26 s.
- ArgoCD had used up its retries on the broken commit (`Failed`, retried 5 times), so staging only recovered when the new commit arrived. ArgoCD checks Git about every 3 minutes, so a terminal check made a minute or two after the staging deploy still showed the old port. A hard refresh (`kubectl -n argocd annotate application <app> argocd.argoproj.io/refresh=hard --overwrite`) forces it.
- Staging then returned to a passing smoke check.

## 6. What the revert exposed: two pipeline bugs
The pipeline run for the revert (#68) passed `secrets-scan`, `test`, `iac-scan`, `build-and-release`, `deploy-dev` and `deploy-staging`, then `deploy-prod` failed at "Verify production is serving the new version":
`./scripts/verify-deploy.sh: No such file or directory` (exit code 127). The step "Roll back production automatically" was skipped.
1. **The workspace was left on the `deploy` branch.** `scripts/promote.sh` ends on the long-lived `deploy` branch. That branch holds an older copy of `scripts/` without `verify-deploy.sh`, so the next step could not find it. It had not shown before because the verify step exits early when `PROD_URL` is empty, and `PROD_URL` was only set once CloudFront existed. Reproduced on a stand-in repository whose `deploy` branch predates the script.
2. **The rollback step could never run.** Its condition was `steps.verify.outcome == 'failure'`. A condition without a status function is treated as `success() && ...`, so after a failed step it is skipped. A failed verification would not have rolled back.

Fix (one pull request): `promote.sh` now returns to the source commit when it exits (`trap ... EXIT`), and the rollback condition is `failure() && steps.verify.outcome == 'failure'`. After the fix merged, the production verification step ran and the deploy completed.

## 7. Findings
- **Staging caught what dev cannot.** The same change passed every pipeline check and dev, and only the staging data layer showed it.
- **A passing migration is not a healthy app.** The migration Job and the application have separate network policies, so the smoke check (which signs in, chats and saves a message) is what proves the application can reach its database.
- **ArgoCD's `Synced / Healthy` is not the deploy result.** The sync result lives in the operation state.
- **The production gate depends on a person.** Nothing links staging's result to the approval button.
- **The drill found two bugs that drill 4 would have hit.** Both were invisible until the first real production verification.

## 8. Prevention
- Send ArgoCD sync failures to Slack, and report staging's result to GitHub as a deployment status so the approval screen shows it (the webhook gap noted in `docs/09-v2-build-day.md`).
- Make `promote.sh` work in a separate git worktree instead of switching the runner's branch, so no later step can be left on the wrong branch.
- Run `verify-deploy.sh` and `rollback.sh` against a deliberately bad release (drill 4) before relying on them.
- Keep the network policy for the database next to the migration Job's policy and review both in the same pull request.

## Evidence
- `17-staging-data/01-role-privileges.png`: part (a), what the application login may and may not do.
- `17-staging-data/02-staging-sync-failed.png`: ArgoCD showing the failed staging sync and the failed smoke Job.
- `17-staging-data/03-ready-degraded.png`: `/api/ready` returning 503 with `database ok false`.
- `17-staging-data/04-prod-approval-rejected.png`: the production approval rejected in GitHub.
