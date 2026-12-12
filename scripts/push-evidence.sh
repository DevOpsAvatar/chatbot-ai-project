#!/usr/bin/env bash
# Commit and push ONLY screenshots and docs to the evidence-v2 branch (a safe backup after each checkpoint).
# Usage: scripts/push-evidence.sh "checkpoint name"
# It refuses to commit anything outside docs/, and tells you which images are new so you can re-check them for secrets.
set -euo pipefail
MSG=${1:?usage: push-evidence.sh "checkpoint name"}
cd "$(git rev-parse --show-toplevel)"
BR=evidence-v2
CUR=$(git branch --show-current)
if [ "$CUR" != "$BR" ]; then
  git rev-parse --verify -q "$BR" >/dev/null && git switch "$BR" || git switch -c "$BR"
fi
OUTSIDE=$(git status --porcelain | awk '{print $2}' | grep -v '^docs/' || true)
if [ -n "$OUTSIDE" ]; then
  echo "STOP: changes outside docs/ (commit or discard them yourself first):"; echo "$OUTSIDE"; exit 1
fi
git add docs
if git diff --cached --quiet; then echo "Nothing new to commit."; exit 0; fi
echo "Files in this commit:"; git diff --cached --name-status
read -rp "Did you blur account ID, IP, email, webhook, keys and passwords in every image above? (yes/no) " A
[ "$A" = "yes" ] || { echo "Not committing. Fix the images, then re-run."; git reset -q; exit 1; }
git commit -q -m "docs: v2 evidence - $MSG

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01Ht4zMq5GxkQsrtKC3kJGVo"
git push -u origin "$BR"
echo "Pushed. Open the new images on GitHub and check them once more."
