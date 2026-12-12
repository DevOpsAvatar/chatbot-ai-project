#!/usr/bin/env bash
# Usage: verify-deploy.sh <public-url> <git-sha> [timeout-seconds]
# Passes only when the NEW version is serving and its database and cache checks are healthy,
# five times in a row. A green pipeline alone does not prove that: a release can crash-loop
# while the old pods keep answering (drill 5 in docs/reports/12-test5-k8s-report.md).
set -euo pipefail
URL=${1:?public url}
SHA=${2:?git sha}
TIMEOUT=${3:-600}
END=$((SECONDS + TIMEOUT))
OK=0
LAST=""
while [ "$SECONDS" -lt "$END" ]; do
  LAST=$(curl -s -m 10 "$URL/api/ready" || true)
  VERSION=$(jq -r '.version // empty' <<<"$LAST" 2>/dev/null || true)
  STATUS=$(jq -r '.status // empty' <<<"$LAST" 2>/dev/null || true)
  if [ "$VERSION" = "$SHA" ] && [ "$STATUS" = ok ]; then
    OK=$((OK + 1)); echo "healthy on $SHA ($OK/5)"
    [ "$OK" -ge 5 ] && { echo "deploy verified: $LAST"; exit 0; }
  else
    OK=0; echo "waiting: serving=${VERSION:-none} status=${STATUS:-none} want=$SHA"
  fi
  sleep 10
done
echo "deploy NOT verified within ${TIMEOUT}s. Last answer: $LAST" >&2
exit 1
