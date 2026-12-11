# Remote state in S3 with native S3 locking (use_lockfile), so no DynamoDB table is needed.
# Needs Terraform 1.11 or newer.
# The bucket name contains your AWS account ID, so it is NOT written here (this repo is public).
# scripts/bootstrap-state.sh creates the bucket and writes terraform/backend.hcl; then run:
#   terraform -chdir=terraform init -backend-config=backend.hcl
terraform {
  backend "s3" {
    key          = "chatbot-ai/terraform.tfstate"
    region       = "us-east-1"
    use_lockfile = true
    encrypt      = true
  }
}
