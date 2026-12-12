#!/usr/bin/env bash
# Proves application logs actually reach CloudWatch (v1 never confirmed this).
# Usage: verify-logs.sh <public-url>
# Sends a request with a unique id, then looks for that id in the cluster's application log group.
set -euo pipefail
URL=${1:?public url}
REGION=${REGION:-us-east-1}
CLUSTER=${CLUSTER:-chatbot-ai}
RID="verify-$(date +%s)-$RANDOM"
echo "request id: $RID"
curl -s -o /dev/null -H "X-Request-Id: $RID" "$URL/api/config"
echo "log groups for this cluster:"
aws logs describe-log-groups --region "$REGION" --log-group-name-prefix "/aws/containerinsights/$CLUSTER" \
  --query 'logGroups[].logGroupName' --output text | tr '\t' '\n'
GROUP="/aws/containerinsights/$CLUSTER/application"
for i in $(seq 1 18); do
  HIT=$(aws logs filter-log-events --region "$REGION" --log-group-name "$GROUP" --filter-pattern "\"$RID\"" \
        --query 'events[0].message' --output text 2>/dev/null || true)
  if [ -n "$HIT" ] && [ "$HIT" != None ]; then echo "FOUND in $GROUP:"; echo "$HIT"; exit 0; fi
  echo "not there yet ($i/18), waiting 10s"; sleep 10
done
echo "NOT FOUND after 3 minutes: application logs are not reaching CloudWatch" >&2
exit 1
