#!/usr/bin/env bash
# Creates the S3 bucket that holds Terraform state. Locking uses S3 itself (use_lockfile),
# so there is no DynamoDB table.
# Safe to re-run: existing resources are left alone and settings are re-applied.
# Run once, before the first `terraform init`. Needs AWS admin credentials.
set -euo pipefail
cd "$(dirname "$0")/.."

REGION=us-east-1
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="chatbot-ai-tfstate-$ACCOUNT"
export AWS_DEFAULT_REGION=$REGION

echo "Bucket: $BUCKET"
if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "  bucket exists, re-applying settings"
else
  echo "  creating bucket"
  aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" >/dev/null # us-east-1 takes no LocationConstraint
  aws s3api wait bucket-exists --bucket "$BUCKET"
fi

aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":true}]}'
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-policy --bucket "$BUCKET" --policy "{
  \"Version\":\"2012-10-17\",
  \"Statement\":[{\"Sid\":\"DenyInsecureTransport\",\"Effect\":\"Deny\",\"Principal\":\"*\",
    \"Action\":\"s3:*\",\"Resource\":[\"arn:aws:s3:::$BUCKET\",\"arn:aws:s3:::$BUCKET/*\"],
    \"Condition\":{\"Bool\":{\"aws:SecureTransport\":\"false\"}}}]}"
aws s3api put-bucket-tagging --bucket "$BUCKET" --tagging 'TagSet=[{Key=Project,Value=chatbot-ai}]'

printf 'bucket = "%s"\n' "$BUCKET" > terraform/backend.hcl

cat <<DONE

State bucket : $BUCKET
Locking      : S3 native lockfile (Terraform 1.11+)
Wrote        : terraform/backend.hcl (git-ignored)

Next: terraform -chdir=terraform init -backend-config=backend.hcl
      (add -migrate-state if you already have a local terraform.tfstate)
DONE
