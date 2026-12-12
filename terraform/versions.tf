terraform {
  required_version = ">= 1.11"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  # State lives in S3 (see backend.tf). It holds generated database and cache passwords,
  # so the bucket is private, encrypted and versioned. Never commit state files.
}

provider "aws" {
  region = var.region # keep us-east-1: CloudFront-scope WAF must live there
  default_tags {
    tags = { Project = var.name, ManagedBy = "terraform" }
  }
}

data "aws_caller_identity" "me" {}
