# Cost

Rough us-east-1 on-demand estimates. Check the AWS Pricing Calculator; these are not quotes.

| Item | About $/hour |
|---|---|
| EKS control plane (standard support) | 0.10 |
| 2 x m7i-flex.large | 0.19 |
| 2 NAT gateways | 0.09 + data |
| ALB, public IPv4 | 0.05 |
| RDS db.t3.micro Multi-AZ | 0.04 |
| 2 x cache.t3.micro | 0.03 |
| Logs, metrics, WAF, KMS, secrets, other | 0.05 |
| **Total** | **about 0.55** |

6 hours is about $3-4. 24 hours is about $13. A forgotten month is about $400. **Tear down the same day.**

## Savings in this build
- Destroy after each session (biggest saving).
- Standard-support Kubernetes version (extended support costs six times the control-plane fee).
- Free S3 gateway endpoint, 7-day logs, ECR lifecycle rule, small data instances, PriceClass_100.
- Budget alerts at 20, 50 and 80 percent of $25, measured before credits.

If you must pause overnight, destroy everything. Scaling nodes to zero still bills EKS, NAT, ALB, RDS and cache.

## Monitoring
Billing > Budgets, Cost Explorer (filter tag `Project`, after activating it as a cost allocation tag; data lags up to a day), Credits page.

To go further cheaper (and less available): one NAT, `db_multi_az=false`, one cache node.

📸 `13-cost/01-budget.png`, `02-cost-explorer.png`, `03-credits.png`
