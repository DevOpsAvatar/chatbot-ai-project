# Test 2: Availability Zone failure (simulated by losing a node and failing over the database)

**Date:** 8 December 2026, evening (RDS failover event at 23:02 West Africa Time)
**Status:** Partly proven. The node was lost and replaced and the database failover was started. **The load test did not work, so continuous availability during the failure is not proven.**

## Objective
Show that the architecture keeps running when one Availability Zone's capacity is lost: EKS worker node, database and traffic.

## What was done
1. Confirmed the two nodes were in different zones, `us-east-1a` and `us-east-1b` (`01-before.png`).
2. Ran a k6 load test.
3. Terminated the worker node in `us-east-1a` with `aws ec2 terminate-instances`.
4. Forced an RDS Multi-AZ failover from the console ("Reboot with failover").
5. Watched the nodes and pods recover.

## What the evidence shows
- **Node loss and replacement (`02-node-terminated.png`).** The instance went `running` to `shutting-down`; its node became `NotReady`; a replacement node, `ip-10-0-31-46`, then appeared as `Ready` (age 34 s when first seen), while the surviving node `ip-10-0-40-150` stayed `Ready` throughout. The zone of the replacement node was not printed, so it is not claimed here.
- **Pods after recovery (`06-recovered.png`).** Two `chatbot` pods in `chatbot-prod`, both `1/1 Running`, 0 restarts, 11 minutes old, so they were created around the time of the test. Both nodes `Ready`.
- **Database failover (`04-rds-failover-events.png`).** The RDS event list shows "Multi-AZ instance failover started" at 23:02. The matching "failover completed" event and the new primary's zone are not in the capture, so a successful failover is expected but not shown.
- **Site reachable (`05-app-reachable-after-failover.png`).** The CloudFront URL loaded the chat UI. This is the normal app, not the S3 failover page, which was never triggered. It shows the site was reachable at that moment, not for how long.

## What the evidence does not show
- **The k6 run is not valid evidence** (`03-k6-during.png`). It reports 5221 of 5221 requests failed (100%), `status is 200` passed 0 times, and 0 bytes were received. A load test that never reached the app measures nothing, so it cannot support "no interruption". The same terminal shows a dead `kubectl port-forward` to ArgoCD, so the test was most likely aimed at a local address that was no longer forwarding. The k6 target should have been the CloudFront URL.
- No request-level availability figure or recovery time exists for this test.

## Limits of the simulation
Terminating one node is not a full zone outage. A real AZ failure would also remove that zone's NAT gateway, subnets and load-balancer targets. This test covers worker-node loss plus a forced database failover.

## To make this a proper proof (needs the cluster running)
```bash
# traffic to the real front door, with a threshold that is checked
k6 run -e BASE_URL=https://<distribution>.cloudfront.net load-test/load.js
# in another terminal
aws ec2 terminate-instances --instance-ids <instance-in-1a>
kubectl get pods -n chatbot-prod -o wide -w
aws rds describe-events --source-type db-instance --duration 30
```
Record the error rate during the node loss and the time until the replacement node is `Ready`. Capture the RDS "failover completed" event.

## Evidence
- `09-test2-az/01-before.png`, `02-node-terminated.png`, `04-rds-failover-events.png`, `05-app-reachable-after-failover.png`, `06-recovered.png`
- `03-k6-during.png` is kept as a record of the failed load test and is **not** evidence of availability.
