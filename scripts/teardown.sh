#!/usr/bin/env bash
# Destroys everything. Order matters: the ALB must go before the VPC.
set -uo pipefail
REGION=${REGION:-us-east-1}
read -r -p "Type destroy to delete ALL project resources: " ok
[ "$ok" = destroy ] || exit 1

echo "1/4 Removing the app (this deletes the ALB)"
kubectl delete application chatbot-dev chatbot-staging chatbot-prod -n argocd --ignore-not-found --timeout=5m
kubectl delete ingress --all -n chatbot-prod --ignore-not-found --timeout=5m

echo "2/4 Waiting for load balancers to disappear"
for _ in $(seq 1 30); do
  n=$(aws elbv2 describe-load-balancers --region "$REGION" \
        --query "length(LoadBalancers[?starts_with(LoadBalancerName,'k8s-chatbot')])" --output text)
  [ "$n" = 0 ] && break
  sleep 10
done
[ "$n" = 0 ] || { echo "ALB still exists. Delete it in the console, then re-run."; exit 1; }

echo "3/4 terraform destroy"
terraform -chdir=terraform destroy || { echo "destroy failed: fix the error and re-run"; exit 1; }

echo "4/4 Deleting leftover log groups"
for prefix in /aws/containerinsights/chatbot-ai /aws/eks/chatbot-ai /aws/vpc-flow-log; do
  for g in $(aws logs describe-log-groups --region "$REGION" --log-group-name-prefix "$prefix" \
              --query 'logGroups[].logGroupName' --output text); do
    aws logs delete-log-group --region "$REGION" --log-group-name "$g" && echo "deleted $g"
  done
done
bash "$(dirname "$0")/verify-clean.sh"
