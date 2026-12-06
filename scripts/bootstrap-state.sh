#!/usr/bin/env bash
# Creates the S3 bucket and DynamoDB table that hold Terraform state.
# Safe to re-run: existing resources are left alone and settings are re-applied.
# Run once, before the first `terraform init`. Needs AWS admin credentials.
set -euo pipefail
cd "$(dirname "$0")/.."

REGION=us-east-1
TABLE=chatbot-ai-tfstate-lock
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

echo "Table: $TABLE"
if aws dynamodb describe-table --table-name "$TABLE" >/dev/null 2>&1; then
  echo "  table exists"
else
  echo "  creating table"
  aws dynamodb create-table --table-name "$TABLE" \
    --attribute-definitions AttributeName=LockID,AttributeType=S \
    --key-schema AttributeName=LockID,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST \
    --tags Key=Project,Value=chatbot-ai >/dev/null
  aws dynamodb wait table-exists --table-name "$TABLE"
fi

printf 'bucket = "%s"\n' "$BUCKET" > terraform/backend.hcl

cat <<DONE

State bucket : $BUCKET
Lock table   : $TABLE
Wrote        : terraform/backend.hcl (git-ignored)

Next: terraform -chdir=terraform init -backend-config=backend.hcl
      (add -migrate-state if you already have a local terraform.tfstate)
DONE
