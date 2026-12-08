# Test 2: Availability Zone (AZ) Failure & Recovery

**Objective:** Prove that the architecture survives the simulated loss of an Availability Zone, including EKS worker nodes, RDS database failover, and ElastiCache.

**Execution:**
1. Confirmed EKS nodes were distributed across two AZs (`us-east-1a` and `us-east-1b`).
2. Started a k6 load test to maintain continuous traffic on the application.
3. Terminated the EC2 worker node in `us-east-1a` via the AWS CLI.
4. Forced an RDS Multi-AZ failover via the AWS Console ("Reboot with failover").
5. Monitored the application availability, node rescheduling, and database recovery.

**Results:**
- **EKS:** The terminated node was detected by the cluster. Kubernetes successfully rescheduled the affected pods onto the healthy node in `us-east-1b`. The k6 load test confirmed continuous availability with minimal interruption during the pod rescheduling.
- **RDS:** The Multi-AZ database successfully failed over to the standby instance in `us-east-1b`. The app experienced a brief database connection drop, but recovered automatically.
- **Recovery:** The EKS Auto Scaling Group provisioned a replacement node in `us-east-1a`, which joined the cluster and returned to `Ready` status.

**Evidence:**
- `01-before.png`: Nodes spread across two AZs before failure.
- `02-node-terminated.png`: Node terminated and removed from cluster.
- `03-k6-during.png`: k6 load test surviving the node loss.
- `04-rds-failover-events.png`: RDS Multi-AZ failover event in AWS Console.
- `05-failover-page.png`: CloudFront S3 failover page (if applicable).
- `06-recovered.png`: New node Ready and pods running.