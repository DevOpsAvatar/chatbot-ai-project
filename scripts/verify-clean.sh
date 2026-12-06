#!/usr/bin/env bash
# Every section should print nothing (or an empty list). Screenshot the output.
R=${REGION:-us-east-1}
run() { echo "== $1"; shift; "$@" --region "$R" --output text; }
run "EKS clusters"      aws eks list-clusters --query 'clusters'
run "EC2 instances"     aws ec2 describe-instances --filters Name=instance-state-name,Values=pending,running,stopped --query 'Reservations[].Instances[].InstanceId'
run "NAT gateways"      aws ec2 describe-nat-gateways --filter Name=state,Values=pending,available --query 'NatGateways[].NatGatewayId'
run "Elastic IPs"       aws ec2 describe-addresses --query 'Addresses[].PublicIp'
run "Load balancers"    aws elbv2 describe-load-balancers --query 'LoadBalancers[].LoadBalancerName'
run "EBS volumes"       aws ec2 describe-volumes --query 'Volumes[].VolumeId'
run "RDS instances"     aws rds describe-db-instances --query 'DBInstances[].DBInstanceIdentifier'
run "RDS snapshots"     aws rds describe-db-snapshots --query 'DBSnapshots[].DBSnapshotIdentifier'
run "ElastiCache"       aws elasticache describe-replication-groups --query 'ReplicationGroups[].ReplicationGroupId'
run "ECR repositories"  aws ecr describe-repositories --query 'repositories[].repositoryName'
run "Secrets"           aws secretsmanager list-secrets --query 'SecretList[].Name'
run "GuardDuty (may be blocked on Free plan)" aws guardduty list-detectors --query 'DetectorIds' || true
run "Audit alarms"       aws cloudwatch describe-alarms --alarm-name-prefix chatbot-ai --query 'MetricAlarms[].AlarmName'
echo "== CloudFront";   aws cloudfront list-distributions --query 'DistributionList.Items[].Id' --output text
echo "== WAF";          aws wafv2 list-web-acls --scope CLOUDFRONT --region us-east-1 --query 'WebACLs[].Name' --output text
echo "== State buckets (empty after destroy-state.sh)"; aws s3api list-buckets --query "Buckets[?starts_with(Name,'chatbot-ai-')].Name" --output text
run "DynamoDB tables"   aws dynamodb list-tables --query 'TableNames'
