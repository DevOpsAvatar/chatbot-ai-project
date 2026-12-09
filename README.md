# chatbot-ai-project

An AI chatbot (FastAPI) on a two-AZ AWS platform with GitOps, DevSecOps controls, monitoring and failure drills.

![Architecture](docs/architecture/architecture.gif)

**Status:** built and deployed on AWS on 8 December 2026, then torn down the same day. Tests 1, 2 and 5 were run with evidence; test 3 covers the WAF edge block only; test 4 found that the scanner ignores AWS example keys and then blocked a random key at the hook and in CI. See the results table and each report for exactly what was and was not proven.

## Stack
Terraform, VPC, EKS, ECR, ALB, CloudFront, WAF, RDS PostgreSQL, ElastiCache (Valkey), Secrets Manager, External Secrets, ArgoCD, GitHub Actions, SonarQube Cloud, Trivy, gitleaks, cosign, Prometheus, Grafana, CloudWatch audit-log alarms, Slack, Gmail, k6.

## How a change ships
push to `main` → scans and tests → build, smoke test, scan, SBOM, sign → ECR → **dev** → **staging** → manual approval → **production**. Each step renders manifests to the `deploy` branch, which ArgoCD watches.

| Environment | Namespace | Access | Data |
|---|---|---|---|
| Dev | `chatbot-dev` | port-forward | none |
| Staging | `chatbot-staging` | port-forward | none |
| Production | `chatbot-prod` | CloudFront and ALB | RDS and Valkey |

## Documentation
1. [Setup guide](docs/01-setup-guide.md)
2. [Break and fix tests](docs/02-break-fix-tests.md)
3. [Decisions and trade-offs](docs/03-decisions-and-tradeoffs.md)
4. [Security controls](docs/04-devsecops.md)
5. [Cost](docs/05-cost.md)
6. [Teardown](docs/06-teardown.md)

> This costs money while running (planning figure about $1 to $1.50 per hour; see [Cost](docs/05-cost.md)). Read the cost and teardown pages first.

## Run locally
```bash
docker compose up --build
# http://localhost:8000
```
Without `OPENAI_API_KEY` the bot runs in mock mode (replies echo your message). With a key it uses OpenAI Chat Completions; override the model with `OPENAI_MODEL`.

The UI ("Ada") is a single responsive HTML file: light and dark mode, starter prompts, typing indicator, retry on errors and live status.

## Layout
```
app/                FastAPI app, UI, tests, Dockerfile
terraform/          network, EKS, data, CI/CD identity, edge, security and cost
k8s/                base plus dev, staging and prod overlays (kustomize)
gitops/             ArgoCD project and application
platform/           namespaces, secret store, monitoring values
.github/            pipelines, Dependabot, CODEOWNERS
scripts/            bootstrap, bootstrap-state, destroy-state, teardown, verify-clean, promote
load-test/          k6
docs/               guides, architecture, screenshots, reports
```

## Drill results
Times come from commit timestamps and screenshots where available; blank means it was not measured.

| Test | Detected by | Time | Outcome | Report |
|---|---|---|---|---|
| 1 Pipeline failure | `test` job (pytest assertion) | break commit 22:27, fix commit 22:35 | Deployment blocked, live site stayed up | [report](docs/reports/08-test1-cicd-report.md) |
| 2 AZ failure (simulated) | Node `NotReady`, RDS failover event | not timed | Node replaced, pods Running again, DB failover started. The k6 run failed (100% errors, target unreachable), so availability during the loss is **not proven** | [report](docs/reports/09-test2-az-report.md) |
| 3 Threat detection | AWS WAF on CloudFront | at request time | XSS probe blocked with 403 at the edge. **Audit-log alarms built but not run** | [report](docs/reports/10-test3-threat-report.md) |
| 4 Credential leak (fake) | Pre-commit hook, then `secrets-scan` in CI | 12 s in CI | AWS example keys were missed; a random key was blocked at both points and all deploy jobs were skipped. Part B (production) not run | [report](docs/reports/11-test4-leak-report.md) |
| 5 OOMKilled release | `kubectl get pods` | 23:42 to 23:56 | Old pod kept serving, fix by Git revert. Pipeline stayed green: a real gap | [report](docs/reports/12-test5-k8s-report.md) |

Other incident reports: [prod GitOps deployment](docs/reports/05-pipeline-incident.md) and [logging trade-off](docs/reports/06-observability-tradeoffs.md).

## Evidence
Add images as you capture them, for example:
`![ArgoCD synced](docs/screenshots/05-pipeline-gitops/03-argocd-synced.png)`

## Limitations
No custom domain (so Route 53 and Cloudflare are design notes), HTTP between CloudFront and the ALB, no user authentication, single region, lab settings that allow quick deletion. GuardDuty needs a paid plan, so threat detection uses WAF and EKS audit-log alarms (the alarms were not exercised). The CloudWatch log groups showed no stored data and the cause was not verified (see the observability report).

## Credit
Based on the DevOps Shack brief "End-to-End DevOps Automation for a Scalable and Secure AI Chatbot", extended and updated.
