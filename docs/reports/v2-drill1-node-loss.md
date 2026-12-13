# Version 2, drill 1: node loss (run A)

Date: 2026-12-13. Load: `load-test/load.js`, 4 virtual users, about 3 requests per second through the public CloudFront URL, 8 minutes, from one address.
Event: one node in us-east-1a terminated about 2 minutes into the run (`scripts/node-drill.sh`).
This is the version 2 retry of [test 2 from version 1](09-test2-az-report.md), where the load test did not work.

## Pass criteria (fixed before the run)
1. Fewer than 5% of requests fail in the 5 minutes after termination.
2. The last failure occurs within 120 seconds of termination.
3. The replacement node is Ready within 10 minutes.

## Results
| Criterion | Result | Evidence |
|---|---|---|
| 1. Under 5% failed | **Pass**: 0.33% of requests (5 of 1504), 0.13% of checks (2 of 1498) | `09-test2-az/03-k6-node-summary.png` |
| 2. Last failure within 120 s of termination | **PENDING**: the two logged failures were both at 02:38:59.513 UTC (error window 0 s). Termination time: TBD UTC, so the gap is TBD s. | `04-failure-windows.png`, `02-node-terminated.png` |
| 3. Replacement node Ready within 10 minutes | **PENDING**: the node watch shows the replacement and an extra node Ready about 76 s after they appeared. Exact time: TBD. | `02-node-terminated.png`, node watch output |

Raw numbers: 1,504 requests, 5 counted failed by k6, 2 logged as real errors (`/api/me`, same instant). Slowest request 3.34 s, p(95) 416 ms.

## What happened
- After the termination the cluster briefly had three nodes: the replacement plus one added by the Cluster Autoscaler. About 5 minutes later the autoscaler cordoned and removed one, returning to two nodes (one per zone).
- Two earlier attempts at this drill were invalid: the first had a load-test setup failure (sign-up rate limit), the second terminated the node with no load running (`k6-node.log` held no real run). They are not counted.

## Limits to state
- Only one node in us-east-1a was terminated. This is a simulated node loss, not a full availability-zone outage: the zone's subnets, NAT gateway and load balancer targets stayed up.
- Small load (4 virtual users, about 3 requests per second) from a single address.
- 5 failures were counted by k6 but only 2 were logged as errors; the other 3 are most likely rate-limited chat responses (HTTP 429), which the test accepts. Unconfirmed until `grep FAIL k6-node-run2.log` is checked.

## Still to do
- Fill the termination time and the gap for criterion 2, and the Ready time for criterion 3, from the screenshots.
- Run B (database failover) is reported separately.
