I took a simple AI chatbot and built the production-style platform around it on AWS. Then I broke it on purpose, five times. Not everything went to plan, and my write-ups say so.

The build
🔹 Terraform: a VPC across 2 Availability Zones with public, private and data subnets
🔹 EKS running a FastAPI chatbot, with autoscaling, disruption budgets, network policies and read-only developer RBAC
🔹 CloudFront + WAF in front of an ALB, with an S3 failover page
🔹 RDS PostgreSQL Multi-AZ and a replicated Valkey cache
🔹 GitHub Actions: secret scanning, tests, SonarQube, Trivy, SBOM, image signing, then Amazon ECR
🔹 Dev, staging and production, with one image promoted and a manual gate before production
🔹 ArgoCD GitOps, Secrets Manager with External Secrets
🔹 Prometheus, Grafana, EKS audit-log alarms, alerts to Slack and Gmail

Why these choices, and what they cost me
• Three environments as namespaces in one cluster: cheap, but they share failure risk
• EKS over ECS: ArgoCD and the Kubernetes ecosystem, at the price of more complexity and a control-plane fee
• A NAT gateway per zone: no cross-zone dependency, double the NAT bill
• Multi-AZ database: automatic failover, roughly double the instance cost
• GitOps: Git is the source of truth, so quick manual hotfixes get reverted
• CloudFront without a custom domain: free HTTPS for viewers, but HTTP to the origin. Fine for a lab, not for real user data

What I broke, and what actually happened
1️⃣ The pipeline: I committed a failing test. The test job caught it, deployment was blocked and the live site never changed. Break to fix took 8 minutes.
2️⃣ An Availability Zone (simulated): I terminated a worker node and forced an RDS failover. The node was replaced and the pods came back. But my k6 load test pointed at a dead local port-forward instead of the CloudFront URL, so it reported 100% errors and measured nothing. I can't claim zero downtime, so I documented it as "not proven" instead of dressing it up.
3️⃣ Threat detection: WAF blocked an XSS probe with a 403 at the edge. GuardDuty needs a paid plan, so I built EKS audit-log alarms as a substitute, but I did not get to trigger them.
4️⃣ A fake credential leak: my first test used AWS's documented example keys and the scanner ignored them, by design. A random key was caught locally and blocked by the pre-commit hook. When I bypassed the hook, the CI scan failed in 12 seconds and every deploy job was skipped.
5️⃣ A pod memory limit: I set it far too low. The old pod kept serving while the new one crash-looped, and the pipeline stayed green the whole time. Fix was a Git revert.

What I learned
• A green pipeline is not a healthy deployment. Test 5 showed CI can pass while a release is crash-looping, so rollouts need health gates.
• Defence in depth works: the secret was stopped at the pre-commit hook, and when I bypassed it, CI caught it. Neither layer alone is enough.
• Test your tests. A scanner that ignores example keys is behaving correctly, but I only learned that by trying to trip it.
• Verify before you claim. My first AZ test "passed" until I read the numbers. Reporting "not proven" is more useful than a result I can't defend.
• Cheap setups trade money for risk. Namespaces instead of clusters and a lab network saved cost, and the write-ups say exactly what that gave up.
• Plan for the platform's limits. Free-plan restrictions (no GuardDuty) and a GitHub OIDC subject-claim change cost me hours. Reading the real error beat guessing.

What I would do next: health-gated rollouts, TLS end to end, a real domain, signature verification at admission and cross-region recovery.

Total AWS usage: about $[AMOUNT]. Everything torn down within hours, and I verified nothing was left running.

The starting brief was from DevOps Shack; I extended it with the networking, GitOps, security and failure drills. I used AI assistance to scaffold the code and docs.

Code, screenshots and write-ups: https://github.com/DevOpsAvatar/chatbot-ai-project

Documentation explaining all the architectural decisions I made: https://devopsavatar.github.io/chatbot-ai-docs

#DevOps #AWS #Kubernetes #DevSecOps #Terraform #GitOps #CloudEngineering
