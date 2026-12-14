# Drill 6: Cluster Autoscaling (Scale Up & Scale Down)

**Date:** 2026-12-14
**Status:** PASS

## Pre-stated Pass Criteria
1. A workload requiring more resources than currently available causes pods to go `Pending`.
2. The Cluster Autoscaler provisions a new node to accommodate the workload.
3. Once the workload is deleted, the Cluster Autoscaler scales the node group back down.

## Execution & Findings

### Part A: Scale Up
- **Action:** Created a test deployment (`scale-test`) with 10 replicas, each requesting 200m CPU and 256Mi memory. This exceeded the capacity of the existing 2-node cluster.
- **Observation:** Several test pods entered a `Pending` state. The Cluster Autoscaler detected the unschedulable pods and provisioned a third node in `us-east-1a`.
- **Result:** The new node successfully joined the cluster and became `Ready`, allowing the Pending pods to schedule.
- **Evidence:** `docs/screenshots/16-autoscaling/01-pods-pending.png` and `02-scale-up-log.png`

### Part B: Scale Down
- **Action:** Deleted the `scale-test` deployment.
- **Observation:** Once the test pods were removed and the node was underutilized, the Cluster Autoscaler initiated scale-down. The third node was cordoned (`SchedulingDisabled`) and subsequently terminated.
- **Result:** The cluster returned to its baseline of 2 nodes, preventing unnecessary AWS costs.
- **Evidence:** `docs/screenshots/16-autoscaling/03-scale-down.png`

## Limits
- Single run; scale-up and scale-down times were not recorded, so only the direction of the behaviour is shown, not how fast.
- The test pods were small requests on a 2-node cluster; this does not show behaviour under real load.

## Conclusion
**PASS.** The Cluster Autoscaler successfully reacted to workload demands by dynamically adding a node, and correctly cleaned up the node once the workload was removed.
