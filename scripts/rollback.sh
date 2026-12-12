#!/usr/bin/env bash
# Usage: rollback.sh <dev|staging|prod>
# Reverts the most recent deploy commit for one environment on the deploy branch.
# ArgoCD then syncs the previous manifests, which restores the previous image.
set -euo pipefail
ENV=${1:?environment}
git config user.name github-actions
git config user.email github-actions@users.noreply.github.com
git fetch -q origin deploy
git checkout -q -B deploy origin/deploy
BAD=$(git log -1 --format=%H --grep="^deploy($ENV):")
[ -n "$BAD" ] || { echo "no deploy($ENV) commit to revert" >&2; exit 1; }
echo "reverting $(git log -1 --format='%h %s' "$BAD")"
git revert --no-edit "$BAD"
git push -q origin deploy
echo "rolled back $ENV; ArgoCD will restore the previous version"
