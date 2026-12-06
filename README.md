# chatbot-ai-project

An AI chatbot (FastAPI) on a two-AZ AWS platform with GitOps, DevSecOps controls, monitoring and failure drills.

![Architecture](docs/architecture/architecture.gif)

**Status:** scaffold. Update this line, the results table and the screenshots as you verify each stage.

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

> This costs money while running (about $0.55/hour). Read the cost and teardown pages first.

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
| Test | Detected by | Time to detect | Time to recover |
|---|---|---|---|
| 1 Pipeline failure | | | |
| 2 AZ failure (simulated) | | | |
| 3 Threat detection | | | |
| 4 Credential leak (fake) | | | |
| 5 OOMKilled release | | | |

## Evidence
Add images as you capture them, for example:
`![ArgoCD synced](docs/screenshots/05-pipeline-gitops/03-argocd-synced.png)`

## Limitations
No custom domain (so Route 53 and Cloudflare are design notes), HTTP between CloudFront and the ALB, no user authentication, single region, lab settings that allow quick deletion.

## Credit
Based on the DevOps Shack brief "End-to-End DevOps Automation for a Scalable and Secure AI Chatbot", extended and updated.
