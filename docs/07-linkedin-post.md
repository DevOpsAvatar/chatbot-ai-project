Post after finishing. Replace every [bracket] with what actually happened, and delete anything you did not do. Attach architecture.gif.

---
I took a simple AI chatbot and built the production-style platform around it on AWS. Then I broke it on purpose, five times.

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

What I broke
1️⃣ The pipeline → [result]
2️⃣ An Availability Zone (simulated) → [error rate, recovery time]
3️⃣ Threat detection → [what fired, how long]
4️⃣ A fake credential leak → [where it was caught]
5️⃣ A pod memory limit → [how I found and fixed it]

Biggest lesson: [your own words]
What I would do next: TLS end to end, a real domain, signature verification at admission and cross-region recovery.

Total AWS usage: [$ amount]. Torn down the same day.

The starting brief was from DevOps Shack; I extended it with the networking, GitOps, security and failure drills. I used AI assistance to scaffold the code and docs.

Code, screenshots and write-ups: [repo link]

#DevOps #AWS #Kubernetes #DevSecOps #Terraform #GitOps #CloudEngineering
