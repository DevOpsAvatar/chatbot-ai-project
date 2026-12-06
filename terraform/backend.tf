# Remote state in S3, locked with DynamoDB.
# The bucket name contains your AWS account ID, so it is NOT written here (this repo is public).
# scripts/bootstrap-state.sh creates the bucket and table and writes terraform/backend.hcl;
# then run:  terraform -chdir=terraform init -backend-config=backend.hcl
terraform {
  backend "s3" {
    key            = "chatbot-ai/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "chatbot-ai-tfstate-lock" # deprecated upstream in favour of use_lockfile = true
    encrypt        = true
  }
}
