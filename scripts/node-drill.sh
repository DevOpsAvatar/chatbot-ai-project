#!/usr/bin/env bash
# Drill 1, run A, with the timing done for you: start k6, wait 2 minutes of steady load, then terminate
# the node in us-east-1a, then wait for k6 to finish and print the failure windows.
# Usage: scripts/node-drill.sh <public-url> [log-file]
# Refuses to terminate anything unless the cluster is healthy and k6 is really sending traffic.
set -euo pipefail
cd "$(dirname "$0")/.."
URL=${1:?public url}
LOG=${2:-k6-node-run2.log}
ZONE=${ZONE:-us-east-1a}

READY=$(kubectl get nodes --no-headers | grep -c ' Ready ' || true)
[ "$READY" = 2 ] || { echo "STOP: need exactly 2 Ready nodes (one per zone), found $READY. Wait for the autoscaler to settle."; exit 1; }
[ "$(curl -s -m 10 "$URL/api/ready" | jq -r .status)" = ok ] || { echo "STOP: /api/ready is not ok"; exit 1; }
BAD=$(kubectl -n chatbot-prod get pods --no-headers | { grep -v -E ' (Running|Completed) ' || true; } | wc -l)  # finished Job pods are fine
[ "$BAD" = 0 ] || { echo "STOP: some prod pods are not Running"; exit 1; }

echo "Starting k6 (8 minutes), log: $LOG"
k6 run -e BASE_URL="$URL" -e DURATION=8m load-test/load.js > "$LOG" 2>&1 &
K6=$!
sleep 20
kill -0 "$K6" 2>/dev/null || { echo "STOP: k6 exited early. Last lines:"; tail -5 "$LOG"; exit 1; }
echo "k6 is running. Waiting 2 minutes of steady load before terminating a node in $ZONE ..."
sleep 100
kill -0 "$K6" 2>/dev/null || { echo "STOP: k6 died before the termination"; tail -5 "$LOG"; exit 1; }

ID=$(aws ec2 describe-instances --filters Name=tag:eks:cluster-name,Values=chatbot-ai \
  "Name=availability-zone,Values=$ZONE" Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
[ -n "$ID" ] && [ "$ID" != None ] || { echo "STOP: no running instance in $ZONE"; kill "$K6"; exit 1; }
T=$(date -u +%T)
echo "TERMINATING $ID at $T UTC  <-- screenshot this line (09-test2-az/02-node-terminated.png)"
aws ec2 terminate-instances --instance-ids "$ID"
echo "Waiting for k6 to finish (about 6 more minutes) ..."
wait "$K6" || true
echo; tail -25 "$LOG"
echo; echo "== Failure windows (termination at $T UTC)"
./scripts/failure-windows.sh "$LOG" "$T" | tee "${LOG%.log}-windows.txt"
echo "Termination time: $T UTC"
