# Security controls

| Area | Implemented here | Suggested next |
|---|---|---|
| Code | gitleaks (pre-commit and CI), ruff, pytest, pip-audit, SonarQube, Dependabot | CodeQL, signed commits |
| Supply chain | pinned scanner versions, SHA pinning step, SBOM, cosign signing, immutable ECR tags | verify signatures at admission (Kyverno), digest-pinned base image |
| Pipeline | OIDC role limited to one repo, branch and ECR repository; least-privilege token | required reviews, environment approvals |
| Image | slim multi-stage, non-root, OS updates, Trivy gate | distroless |
| IaC | Trivy config scan | make Terraform findings blocking after triage |
| GitOps | AppProject limits repo, namespace and kinds | SSO, disable ArgoCD admin |
| Kubernetes | Pod Security `restricted`, read-only filesystem, no capabilities, no API token, requests/limits, PDB | Kyverno policies, GuardDuty Runtime Monitoring (Paid plan) |
| Network | private subnets, NACLs, security groups, default-deny NetworkPolicy, API limited to your IP, WAF | TLS to the ALB, private API endpoint |
| Secrets and IAM | Secrets Manager, External Secrets scoped to `chatbot/*`, Pod Identity | automatic rotation |
| Data | not public, encrypted at rest, TLS | IAM database auth, non-owner app user, longer backups |
| Detect | EKS audit-log alarms (GuardDuty needs a Paid plan), EKS audit logs, flow logs, DAST (ZAP) | Security Hub, CloudTrail alerting |
| Environments | per-environment namespaces, secrets and access; quotas on non-prod; production approval | separate accounts or clusters |
| RBAC | developer role: read-only in prod, limited debugging in dev and staging | more personas via access entries |

Known gaps: the app has no user authentication; the app uses the database owner account; External Secrets can read all `chatbot/*` secrets, so someone able to merge manifests could point dev at a production secret: review changes to ExternalSecrets.
