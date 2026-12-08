variable "region" { default = "us-east-1" }
variable "name" { default = "chatbot-ai" }
variable "kubernetes_version" { default = "1.36" }
variable "node_instance_type" { default = "m7i-flex.large" }
variable "github_repo" {
  type        = string
  description = "owner/repo, e.g. yourname/chatbot-ai-project"
}
variable "alert_email" { type = string }
variable "my_ip_cidr" {
  type        = string
  description = "Your public IP with /32. Only this IP can reach the Kubernetes API."
}
variable "db_multi_az" { default = true }
# GuardDuty returns SubscriptionRequiredException on the AWS Free plan, so it is off by default.
# Threat detection uses EKS audit-log alarms instead (see security_cost.tf).
variable "enable_guardduty" { default = false }
variable "alb_dns_name" {
  default     = ""
  description = "Set after the Ingress creates the ALB; this switches on CloudFront and WAF."
}
variable "monthly_budget_usd" { default = "25" }

# GitHub now defaults to immutable OIDC subjects that include numeric IDs, e.g.
# "repo:Owner@123/repo@456". Find yours: gh api repos/OWNER/REPO/actions/oidc/customization/sub
# Leave empty to trust the plain "repo:owner/name" form.
variable "github_oidc_prefix" {
  type    = string
  default = ""
}
