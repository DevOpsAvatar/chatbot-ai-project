# Decisions and trade-offs

## Platform
| Choice | Why | Trade-off | Alternative |
|---|---|---|---|
| EKS only | one orchestrator; ArgoCD and the K8s drill need Kubernetes | control-plane fee, more to learn | ECS Fargate: simpler, no control-plane fee, but ArgoCD does not deploy to it. Dropped to avoid running two platforms |
| Managed node group, 2 x m7i-flex.large | room for monitoring and ArgoCD | fixed size; max 4 but no node autoscaler installed | Karpenter (better scaling, more setup); Fargate |
| Terraform with community modules | less code, maintained defaults | less visibility into each resource | hand-written resources; eksctl |

## Network
| Choice | Why | Trade-off |
|---|---|---|
| 2 AZs | survives one zone failing | cross-zone data charges; 3 AZs gives more headroom |
| Public / private / data subnets | only the ALB and NAT face the internet | more routing to understand |
| NAT gateway per AZ | no cross-zone dependency for egress | doubles NAT cost. One NAT is cheaper but is a single point of failure |
| NACLs plus security groups | second, subnet-level layer | stateless, need ephemeral ports, easy to break replication. Private subnets keep the default NACL |
| S3 gateway endpoint | free; ECR layer downloads skip NAT | S3 only. Interface endpoints for ECR, STS, logs cost per hour |
| VPC Flow Logs, 7 days | network forensics | log ingestion cost |

## Traffic, availability and DR
| Choice | Why | Trade-off |
|---|---|---|
| ALB via AWS Load Balancer Controller | native, multi-AZ, health checks. The brief's community ingress-nginx was retired in March 2026 | AWS-specific annotations |
| CloudFront | HTTPS without owning a domain, edge caching, WAF attach point | slow to deploy; HTTP between CloudFront and ALB |
| AWS WAF on CloudFront | managed OWASP-style rules and rate limit | monthly and per-request cost; false positives |
| ALB open only to the CloudFront prefix list | blocks direct access | any CloudFront distribution is in that list. Add a secret origin header or VPC origins for stronger isolation |
| S3 failover page | something to show when the origin is down | origin failover covers GET/HEAD only, not chat POSTs |
| RDS Multi-AZ | automatic standby failover | about double the instance cost; standby serves no reads |
| Valkey with replica | automatic cache failover | second node cost; cache is rebuildable so one node is defensible |
| Rolling update, maxUnavailable 0 | no capacity drop, built in | no instant switch-back. Blue/green or canary (Argo Rollouts) gives that for more resources and setup |

**HTTP origin:** traffic from CloudFront to the ALB is not encrypted. Do not send real personal data. With a domain, add an ACM certificate and an HTTPS listener.

**DR scope:** this is high availability in one region, not regional disaster recovery. Rebuild is Terraform plus Git; data recovery relies on 1 day of RDS backups, and teardown deletes them. Regional DR would add cross-region snapshot copies, ECR replication, a second stack and DNS failover.

## Route 53 and Cloudflare (design only: no domain)
With a domain you would: create a Route 53 hosted zone, request an ACM certificate in us-east-1, add the name to CloudFront, create alias A/AAAA records, and optionally health-check failover records to a second region.

Cloudflare could instead provide DNS, CDN and WAF in front of the ALB.
| | AWS (Route 53 + CloudFront + WAF) | Cloudflare |
|---|---|---|
| Strength | IAM, Terraform and logs in one place; covered by AWS billing | generous free plan, DDoS protection, simple |
| Weakness | pay per use | another vendor and set of credentials; advanced WAF is paid |

Stacking Cloudflare in front of CloudFront gives two caches and two WAFs to debug, so pick one. This build uses AWS.

**Do not cache chat responses at a CDN** (the brief suggests it): replies could be served to the wrong user and POSTs are not cacheable. Caching happens in Valkey, keyed on the message hash. That is still shared between users, so a real product would scope keys per user.

## Delivery
| Choice | Why | Trade-off |
|---|---|---|
| GitHub Actions | no CI server to run | tied to GitHub. Jenkins is flexible but needs hosting and patching. Maven is dropped: this is Python |
| SonarQube Cloud | code quality with no server | free tier is for public code |
| ECR instead of Docker Hub | IAM auth, same region, scan on push, immutable tags | AWS-only; storage cost |
| ArgoCD pull-based GitOps | CI holds no cluster credentials; Git is the record; self-heal | one more system; manual hotfixes get reverted |
| `deploy` branch for image tags | bot never writes to `main` | the branch must be protected too (see test 4) |

## Environments
| Choice | Why | Trade-off |
|---|---|---|
| dev, staging, prod as namespaces in one cluster | almost no extra cost | shared cluster, nodes and network: a cluster failure or upgrade hits all three. Companies often use separate accounts or clusters |
| Build once, promote the same image and its config | what was tested is what ships | rendered manifests live on the `deploy` branch |
| Manual approval before production only | simple gate | staging follows dev automatically with no cluster health check; the approver must look |
| No database or cache in dev and staging | cost and setup time | staging will not catch database or cache problems |

## Terraform state
| Choice | Why | Trade-off |
|---|---|---|
| S3 bucket with versioning and encryption | state is never only on your laptop; old versions can be recovered | state holds the generated database and cache passwords in plain text, so access to the bucket equals access to those passwords |
| DynamoDB lock table (pay per request) | stops two applies writing at once | the S3 backend's `dynamodb_table` setting is deprecated in favour of `use_lockfile = true` (S3-native locking, no table). Both work today; the table adds a service to create and delete |
| Bucket name set at init, not in the file | the name contains the account ID and the repo is public | one extra init flag |
| Bucket lives outside Terraform | Terraform can't manage the place its own state is stored | it must be deleted last in teardown, by script |

To move to native locking later: replace the `dynamodb_table` line in `backend.tf` with `use_lockfile = true`, run `terraform init -reconfigure -backend-config=backend.hcl`, and delete the table.

## Operations
| Choice | Why | Trade-off |
|---|---|---|
| Secrets Manager + External Secrets | no secrets in Git; central rotation | pods need a restart to pick up changes; synced Secrets exist in the cluster; generated passwords are also in Terraform state |
| EKS Pod Identity | per-controller IAM, no static keys | EKS-specific |
| Prometheus + Grafana | standard Kubernetes metrics | uses node memory; no persistent storage here |
| CloudWatch logs instead of ELK | one add-on; ELK is heavy for two nodes | ingestion cost, weaker search. Loki is the other lighter option |

## Threat detection on the Free plan
| Choice | Why | Trade-off |
|---|---|---|
| EKS audit-log metric filters and CloudWatch alarms instead of GuardDuty | GuardDuty returned `SubscriptionRequiredException` on the Free plan. Upgrading to Paid is irreversible, so the project stays Free | only catches behaviour we wrote a rule for (exec into pods, secret reads, hostNetwork pods). No threat intelligence, no anomaly detection, no DNS or crypto-mining findings. GuardDuty on a Paid plan is the production answer |

## Changes forced by the real build (8 December 2026)
| Change | What happened | Trade-off or lesson |
|---|---|---|
| ALB restricted to CloudFront, plus a header check | The ALB security group only allows the CloudFront prefix list (opening the ALB address directly timed out: `06-edge/02-alb-blocked.png`). A header condition was added on top (`5f99dd6`) | The header value is hardcoded in `terraform/edge.tf` and `k8s/overlays/prod/ingress.yaml` in a public repo, so it is not a secret. The annotation is named `conditions.default` while the backend service is `chatbot`, so it probably never took effect, and it was not tested. The prefix-list rule is the proven control. A better design uses a random value kept in Secrets Manager, and the annotation named after the service |
| CloudWatch auto-injection disabled on the namespaces | The add-on injected an OpenTelemetry init container that the `restricted` Pod Security level rejected (`7f2f6eb`, `a891acb`); production stayed down until it was fixed (`reports/05-pipeline-incident.md`) | Disabling it removes auto-instrumentation (tracing). Whether application logs reached CloudWatch was not verified, so no log-loss claim is made (`reports/06-observability-tradeoffs.md`) |
| OIDC trust uses the repo's immutable subject | GitHub's subject includes numeric IDs (`repo:Owner@id/repo@id`), so the plain-name trust policy was refused (`d063081`) | More robust against rename or recreation of a repo; the prefix is a variable |
| SNS topic policy statements need unique `Sid`s | The first apply failed on the policy (`fce637f`) | Small, but only found by running it |
| `pip` removed from the runtime image | Trivy blocked the build on CVEs in pip's vendored packages (`a3cc744`) | Smaller image; no package installs at runtime |
| Hotspot DNS dropped during apply | Name lookups to AWS failed mid-apply; re-running `terraform apply` finished the rest | Use a stable network; Terraform is safe to re-run |
