#!/usr/bin/env bash
# LAST step of teardown: deletes the state bucket (all versions) and the lock table.
# Only run after `terraform destroy` has finished, because it deletes the record of what Terraform built.
set -euo pipefail
cd "$(dirname "$0")/.."

REGION=us-east-1
TABLE=chatbot-ai-tfstate-lock
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="chatbot-ai-tfstate-$ACCOUNT"
export AWS_DEFAULT_REGION=$REGION

if [ -f terraform/backend.hcl ] && [ -n "$(terraform -chdir=terraform state list 2>/dev/null)" ]; then
  echo "Terraform still manages resources. Run terraform destroy first." >&2
  exit 1
fi
read -r -p "Type delete-state to remove $BUCKET and $TABLE: " ok
[ "$ok" = delete-state ] || exit 1

if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  while :; do
    ITEMS=$(aws s3api list-object-versions --bucket "$BUCKET" --max-items 1000 --output json \
      | jq -c '{Objects: ([.Versions[]?, .DeleteMarkers[]?] | map({Key, VersionId})), Quiet: true}')
    [ "$(jq '.Objects | length' <<<"$ITEMS")" -eq 0 ] && break
    aws s3api delete-objects --bucket "$BUCKET" --delete "$ITEMS" >/dev/null
  done
  aws s3api delete-bucket --bucket "$BUCKET"
  echo "deleted bucket $BUCKET"
fi
if aws dynamodb describe-table --table-name "$TABLE" >/dev/null 2>&1; then
  aws dynamodb delete-table --table-name "$TABLE" >/dev/null
  echo "deleted table $TABLE"
fi
rm -f terraform/backend.hcl
