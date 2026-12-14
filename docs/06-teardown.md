# Teardown

First, save every screenshot, and check `git status`. Take the cost screenshots (`13-cost/`) before you start: Cost Explorer and credits do not need the stack, but nothing else you captured from the cluster survives teardown.

Before running the script, check `kubectl get nodes` works. The first step of the script deletes the ArgoCD apps and the ingress with `kubectl`, so if your IP has changed and the cluster's `publicAccessCidrs` still holds the old one, it fails at that step and the load balancer it was meant to remove blocks the VPC delete. Fix the CIDR first (`aws eks update-cluster-config --name chatbot-ai --resources-vpc-config publicAccessCidrs="<your-ip>/32"`, then `aws eks wait cluster-active --name chatbot-ai`).

```bash
./scripts/teardown.sh | tee teardown.log
```
The script asks you to type `destroy`. Terraform then asks for `yes`.
It deletes the ArgoCD app and Ingress (removing the ALB Terraform does not know about), waits, runs `terraform destroy` (type `yes`; CloudFront takes a while), removes leftover log groups, and lists what remains.

## Last: delete the Terraform state storage
`teardown.sh` leaves the state bucket (version 1 also had a lock table; version 2 uses the S3 lockfile instead), because `terraform destroy` needs it. Once it has finished and `terraform state list` is empty:
```bash
./scripts/destroy-state.sh
```
It refuses to run while Terraform still manages resources, asks you to type `delete-state`, then removes every object version, the bucket and the table. Skip this and about a cent a month is left behind, but a lasting leftover is untidy.

## If destroy gets stuck
| Problem | Fix |
|---|---|
| VPC or subnet `DependencyViolation` | EC2 console: delete leftover `k8s-` load balancers, target groups, security groups, network interfaces; re-run |
| Application stuck deleting | check the LB controller is still running; as a last resort remove the finalizer and delete the ALB by hand |
| Destroy says the state bucket is missing | do not run `destroy-state.sh` first. If it happened, the state is gone: use the next row |
| State lost | delete by the tag `Project=chatbot-ai` using Resource Groups > Tag Editor |

## Verify
```bash
./scripts/verify-clean.sh
```
All sections should be empty, apart from things you had before this project. Also check:
- Console region selector: us-east-1 (and no stray resources elsewhere)
- RDS automated backups and snapshots, EBS snapshots
- CloudWatch log groups
- KMS: the EKS key shows "pending deletion"
- AWS Budgets: keep the alert a few days
- Next day and again after 3 days: Bills and Cost Explorer show no new usage

Also revoke the Slack webhook, Gmail app password and SonarQube token if you no longer need them, and remove the repo variables.

📸 `14-teardown/01-destroy-complete.png`, `02-verify-clean.png`, `03-bills-next-day.png` (version 1). Version 2: `14-teardown/03-v2-destroy-complete.png`, `04-v2-verify-clean.png`, and the final bill about 48 hours later.

## Result of the version 1 run (8 to 9 December 2026)
- `terraform destroy`: **136 resources destroyed**. The script then deleted the four leftover CloudWatch log groups.
- `verify-clean.sh`: every section empty (EKS, EC2, NAT, Elastic IPs, load balancers, EBS, RDS and snapshots, ElastiCache, ECR, secrets, CloudFront, WAF).
- The GuardDuty line prints `SubscriptionRequiredException`. That is expected on the Free plan and means GuardDuty was never active, not that something was left behind.
- Next-day billing check still to do (`14-teardown/03-bills-next-day.png`).

## Result of the version 2 run (12 to 14 December 2026)
- Stack running from about 23:37 Lagos on 12 December. Planning rate about $1 to $1.50 an hour.
- Teardown started: not yet recorded.
- `terraform destroy` resource count: not yet recorded.
- `verify-clean.sh` output: not yet recorded.
- Final bill (Cost Explorer lags about 24 hours; check after 48): not yet recorded.

This section is filled in from the real outputs after the run. Anything that is not captured stays "not recorded".
