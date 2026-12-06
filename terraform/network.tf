locals {
  azs           = ["${var.region}a", "${var.region}b"]
  public_cidrs  = ["10.0.0.0/24", "10.0.1.0/24"]
  private_cidrs = ["10.0.16.0/20", "10.0.32.0/20"]
  data_cidrs    = ["10.0.48.0/24", "10.0.49.0/24"]
}

module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 6.0"

  name             = var.name
  cidr             = "10.0.0.0/16"
  azs              = local.azs
  public_subnets   = local.public_cidrs
  private_subnets  = local.private_cidrs
  database_subnets = local.data_cidrs

  enable_nat_gateway     = true
  one_nat_gateway_per_az = true # an AZ failure must not cut egress for the other AZ

  public_subnet_tags  = { "kubernetes.io/role/elb" = 1 }
  private_subnet_tags = { "kubernetes.io/role/internal-elb" = 1 }

  # NACLs are stateless, so return traffic needs the ephemeral port range.
  public_dedicated_network_acl = true
  public_inbound_acl_rules = [
    { rule_number = 100, rule_action = "allow", protocol = "tcp", from_port = 80, to_port = 80, cidr_block = "0.0.0.0/0" },
    { rule_number = 110, rule_action = "allow", protocol = "tcp", from_port = 443, to_port = 443, cidr_block = "0.0.0.0/0" },
    { rule_number = 120, rule_action = "allow", protocol = "tcp", from_port = 1024, to_port = 65535, cidr_block = "0.0.0.0/0" },
    { rule_number = 130, rule_action = "allow", protocol = "-1", from_port = 0, to_port = 0, cidr_block = "10.0.0.0/16" },
  ]

  database_dedicated_network_acl = true
  database_inbound_acl_rules = concat(
    [for i, c in local.private_cidrs :
    { rule_number = 100 + i, rule_action = "allow", protocol = "tcp", from_port = 5432, to_port = 6379, cidr_block = c }],
    [for i, c in local.data_cidrs : # cache replication between the two data subnets
    { rule_number = 200 + i, rule_action = "allow", protocol = "-1", from_port = 0, to_port = 0, cidr_block = c }],
  )
  database_outbound_acl_rules = concat(
    [{ rule_number = 100, rule_action = "allow", protocol = "tcp", from_port = 1024, to_port = 65535, cidr_block = "10.0.0.0/16" }],
    [for i, c in local.data_cidrs :
    { rule_number = 200 + i, rule_action = "allow", protocol = "-1", from_port = 0, to_port = 0, cidr_block = c }],
  )

  enable_flow_log                                 = true
  create_flow_log_cloudwatch_log_group            = true
  create_flow_log_cloudwatch_iam_role             = true
  flow_log_cloudwatch_log_group_retention_in_days = 7
}

resource "aws_vpc_endpoint" "s3" {
  vpc_id          = module.vpc.vpc_id
  service_name    = "com.amazonaws.${var.region}.s3"
  route_table_ids = module.vpc.private_route_table_ids
}
