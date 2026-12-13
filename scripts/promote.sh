#!/usr/bin/env bash
# Usage (CI only): promote.sh <dev|staging|prod> <image:tag>
# Renders one environment from the checked-out commit and commits it to the deploy branch,
# so config and image are promoted together and other environments are untouched.
set -euo pipefail
ENV=$1
IMAGE=$2
SOURCE=$(git rev-parse HEAD)
# Always leave the workspace on the source commit, so later CI steps still find scripts/
trap 'git checkout -q --detach "$SOURCE" 2>/dev/null || true' EXIT
git config user.name github-actions
git config user.email github-actions@users.noreply.github.com

OUT=$(mktemp)
(cd "k8s/overlays/$ENV" && kustomize edit set image "chatbot=$IMAGE")
kustomize build "k8s/overlays/$ENV" > "$OUT"
git checkout -q -- k8s

for _ in 1 2 3; do
  if git fetch -q origin deploy 2>/dev/null; then
    git checkout -q -B deploy origin/deploy
  else
    git checkout -q -B deploy "$SOURCE"
  fi
  mkdir -p "rendered/$ENV"
  cp "$OUT" "rendered/$ENV/all.yaml"
  git add "rendered/$ENV"
  if git diff --cached --quiet; then echo "$ENV already up to date"; exit 0; fi
  git commit -q -m "deploy($ENV): ${IMAGE##*:}"
  git push -q origin deploy && exit 0
  git checkout -q --detach "$SOURCE" # someone else pushed first: retry
done
echo "could not push to deploy" >&2
exit 1
