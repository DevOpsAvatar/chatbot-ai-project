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

These are estimates. Observed figures are below; use a planning rate of about $1 to $1.50 per hour to be safe.

6 hours at the estimate is about $3-4. 24 hours is about $13. A forgotten month is about $400. **Tear down the same day.**

## Savings in this build
- Destroy after each session (biggest saving).
- Standard-support Kubernetes version (extended support costs six times the control-plane fee).
- Free S3 gateway endpoint, 7-day logs, ECR lifecycle rule, small data instances, PriceClass_100.
- Budget alerts at 20, 50 and 80 percent of $25, measured before credits.

If you must pause overnight, destroy everything. Scaling nodes to zero still bills EKS, NAT, ALB, RDS and cache.

## Monitoring
Billing > Budgets, Cost Explorer (filter tag `Project`, after activating it as a cost allocation tag; data lags up to a day), Credits page.

To go further cheaper (and less available): one NAT, `db_multi_az=false`, one cache node.

📸 `13-cost/00-rehearsal-cost.png`, `01-budget.png`, `02-cost-explorer.png`, `03-credits.png`

## Observed (8 to 9 December 2026)
- AWS Budgets showed **$3.46 of $25** spent (before credits) shortly after teardown. Billing data lags by up to a day, so treat this as provisional and confirm it the next day.
- Credits remaining: **$158.40** (Free Tier page).
- The budget showed **"0/1 email verified"**: the alert address was never verified, so budget emails would not have been sent. Verify the address when it is created.
- The Cost Explorer total shows -$0.00 because credits are applied. For real figures, group by Service and exclude the Credit charge type.

## Version 2 additions (estimates)
| Item | About $/hour |
|---|---|
| Staging RDS db.t3.micro, single instance | 0.02 |
| Staging cache.t3.micro, one node | 0.02 |
| Extra node while the autoscaler drill runs (m7i-flex.large) | 0.10 |
| Kyverno and autoscaler pods (run on existing nodes) | 0 |
Planning figure for a nine hour build day: about $10 to $15. The free model APIs cost nothing but have rate limits.
