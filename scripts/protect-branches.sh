#!/usr/bin/env bash
# Makes the secret scan, tests and IaC scan REQUIRED before anything reaches main.
# Needs: gh logged in as an admin of the repo. Usage: protect-branches.sh [owner/repo]
# After this, push to a branch and open a pull request: direct pushes to main are blocked.
set -euo pipefail
REPO=${1:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
gh api -X PUT "repos/$REPO/branches/main/protection" --input - <<JSON
{
  "required_status_checks": { "strict": true, "contexts": ["secrets-scan", "test", "iac-scan"] },
  "enforce_admins": true,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
echo "main now requires: secrets-scan, test, iac-scan (admins included)"
gh api "repos/$REPO/branches/main/protection/required_status_checks" --jq '.contexts'
