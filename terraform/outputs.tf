output "cluster_name" { value = module.eks.cluster_name }
output "vpc_id" { value = module.vpc.vpc_id }
output "ecr_repository_url" { value = aws_ecr_repository.app.repository_url }
output "ci_role_arn" { value = aws_iam_role.ci.arn }
output "developer_role_arn" { value = aws_iam_role.developer.arn }
output "cloudfront_url" {
  value = local.edge == 1 ? "https://${aws_cloudfront_distribution.this[0].domain_name}" : "not created yet"
}
