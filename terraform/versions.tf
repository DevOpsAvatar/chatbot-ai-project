terraform {
  required_version = ">= 1.9"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  # Local state is used for this short-lived lab. State holds generated passwords:
  # never commit it. For a long-lived project use an encrypted S3 backend with use_lockfile = true.
}

provider "aws" {
  region = var.region # keep us-east-1: CloudFront-scope WAF must live there
  default_tags {
    tags = { Project = var.name, ManagedBy = "terraform" }
  }
}

data "aws_caller_identity" "me" {}
