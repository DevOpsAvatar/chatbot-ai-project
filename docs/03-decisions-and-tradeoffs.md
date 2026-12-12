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
| S3 native locking (`use_lockfile = true`) | stops two applies writing at once with no extra service. Version 1 used a DynamoDB lock table, which the S3 backend now marks as deprecated | needs Terraform 1.11 or newer |
| Bucket name set at init, not in the file | the name contains the account ID and the repo is public | one extra init flag |
| Bucket lives outside Terraform | Terraform can't manage the place its own state is stored | it must be deleted last in teardown, by script |

Version 1 used `dynamodb_table`; version 2 switched to `use_lockfile = true`, which writes a lock object next to the state file.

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


## Changes forced by the local version 2 run (12 December 2026)
Found while running Ada on a laptop with Docker Compose, before any AWS spend.
| Change | What happened | Trade-off or lesson |
|---|---|---|
| Fallback model is Gemini, not Cerebras or Mistral | The Cerebras site would not load. A Mistral key was refused with `402 billing_no_api_budget_configured` because the account had no active plan. A Gemini key from Google AI Studio worked straight away. The provider list is now Groq, then Gemini | `/api/ready` lists a provider as soon as a key is present, not when the key works. Test every key with a real call (`scripts/check-llm.sh`) |
| Gemini default pinned to `gemini-3.5-flash-lite` | Timed with `curl`: `gemini-flash-latest` took 34 seconds, the lite models about 1.3 seconds, and `gemini-2.5-flash-lite` returned 404. The app gives each provider 20 seconds, so the slow alias would have timed out as a fallback | Time each candidate model before choosing one. A pinned name keeps drill results reproducible, but pinned names are eventually retired, so re-check before the build day |
| Login throttle test made deterministic | `test_login_attempts_are_throttled` failed once: seven attempts straddled a minute boundary (four in one minute, three in the next), so no counter passed the limit of 5. The limiter counts per calendar minute (a fixed window) | The test now freezes the clock. The real trade-off: a fixed window allows up to twice the limit across a boundary. A sliding window would be the later improvement |
| Shell variables beat `.env` in Docker Compose | A test with a deliberately bad Groq key still returned Groq answers, because keys exported earlier with `set -a; . ./.env` take priority over `.env`. After clearing them, Groq returned `401` as intended | Load keys for a one-off check inside a subshell `( set -a; . ./.env; ... )`, or `unset` them afterwards |
| Integration tests need the database port and the local admin password | The tests failed with connection refused, then with a password error. Compose does not publish the database or cache ports, and the tests default to the CI password | A local-only `docker-compose.override.yml` (kept out of git) publishes the ports, and the run uses `TEST_DB_ADMIN_PASSWORD=local-admin-only`. All 42 tests then passed |
| Fallback proven locally | With a deliberately bad Groq key, Groq returned `401` and Ada still answered through Gemini (`01-local/04-fallback-groq-to-gemini.png`) | A fallback is only real once you have broken the primary on purpose and watched it take over |

## Version 2 decisions

### Application
| Choice | Why | Trade-off |
|---|---|---|
| Free OpenAI-compatible models: Groq first, Gemini as fallback | no card, no paid plan, the existing `openai` client only needs a different base URL; two providers means one rate limit does not take Ada down | free tiers change and have no SLA; small per-minute token limits, so only the last 10 messages are sent as context; prompts go to a third party, so no real personal data |
| Accounts in the app: scrypt password hashes, signed session cookie (HttpOnly, SameSite=Lax, Secure outside local runs) | free, no extra service, easy to demo and test | sessions are stateless, so logging out removes the cookie but cannot revoke a stolen one before it expires (7 days). Amazon Cognito is the managed alternative |
| Per-user keys in Valkey (`u:<id>:ctx`, `u:<id>:rl:...`), conversation window of 10 messages, 24 hour expiry | one person's context can never reach another; version 1 shared replies across everyone by message hash | the cache is a convenience: if it is empty, context is rebuilt from Postgres |
| Rate limits per user (20 a minute, 200 a day) and per address for sign-up and sign-in | protects the free model quota and slows password guessing | counters fail open if Valkey is down, so an outage never locks people out |
| Persona prompt forbids invented rumours about real people | a model asked to gossip will otherwise make things up about real names | a prompt is a guide, not a guarantee; it is not a moderation system |

### Data and access
| Choice | Why | Trade-off |
|---|---|---|
| App connects as `ada_app` (rows only); a migration Job with the admin login runs before each sync | a stolen app credential cannot drop tables or edit accounts. Proven by tests against real Postgres and by drill 7 | one more moving part (hook Jobs, a second secret) |
| Small separate RDS and Valkey in staging (single instance, no standby) | catches data-layer problems (permissions, network policy, TLS, migrations) before production | costs a little more per hour; staging cannot show failover behaviour |
| Dev stays without a database or cache | cheapest place to test the app code | users and chats vanish on restart; dev cannot catch data-layer problems |

### Delivery and safety
| Choice | Why | Trade-off |
|---|---|---|
| Post-sync smoke check in every environment | proves the NEW version serves, reaches its backends and gets a model reply, not just that some pod answers | failure shows in ArgoCD, not in the pipeline, for dev and staging |
| Production gate in CI (waits for the new version on the public URL) plus automatic rollback of the deploy branch | closes the version 1 gap where a crash-looping release left the pipeline green | rollback reverts only the deploy branch; `main` still contains the bad change and must be reverted by pull request |
| Branch protection requires `secrets-scan`, `test`, `iac-scan` | the scan was running but the merge button still worked | all changes go through pull requests |
| Kyverno verifies cosign signatures at admission, two replicas, fail closed | signing was meaningless until something checked it | if Kyverno is unreachable, new pods are refused, hence two replicas spread across nodes. Policy and flags depend on the chart version and must be checked on build day |
| Cluster Autoscaler, 2 to 4 nodes | extra pods get capacity without manual work | scale-up takes minutes; four nodes is a hard ceiling |

## If this were a real product (documented, not built)

### HTTPS from CloudFront to the ALB
The edge stays HTTP between CloudFront and the ALB here, because a trusted certificate needs a domain name this project does not own. With one:
1. Register a domain and create a Route 53 hosted zone.
2. Request an ACM certificate for `api.<domain>` (or similar) in the ALB's region, validated by DNS; request another in `us-east-1` for the CloudFront name.
3. Add an HTTPS (443) listener to the ALB with the certificate through the Ingress annotations (`alb.ingress.kubernetes.io/listen-ports`, `certificate-arn`), and redirect 80 to 443.
4. Set the CloudFront origin protocol policy to `https-only` and the origin domain to the name on the certificate (the default ALB address will not match it).
5. Allow only port 443 from the CloudFront prefix list in the ALB security group.
An alternative that needs no domain is a CloudFront VPC origin, which makes the ALB private. That removes the public exposure but still carries HTTP inside AWS.

### GuardDuty
GuardDuty needs a paid AWS plan, and moving off the Free plan cannot be undone, so version 2 stays on audit-log alarms. In a real account:
1. Enable a detector with EKS audit-log monitoring and runtime monitoring, S3 and RDS login protection.
2. `terraform/security_cost.tf` already has the EventBridge rule and SNS target, switched off by `enable_guardduty = false`; set it to `true` and findings reach the same alert email.
3. Tune: suppress known-benign findings, route high severity to paging and the rest to a daily digest.
4. Expect a cost that grows with log volume (there is a trial period, so check current pricing first).
The audit-log alarms remain useful because they catch behaviour specific to this app (exec into a pod, reading production secrets).

### Separate accounts or clusters per environment
One cluster with three namespaces is cheap and shares failure risk: a cluster upgrade or outage hits all three. A real setup would use an AWS Organization with separate accounts for production and non-production, each with its own cluster, state and identities, and promote the same signed image between them. Not built because it multiplies the baseline cost (another control plane, NAT gateways, nodes) for little extra proof.
