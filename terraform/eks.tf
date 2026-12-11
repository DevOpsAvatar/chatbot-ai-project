module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 21.0"

  name               = var.name
  kubernetes_version = var.kubernetes_version
  vpc_id             = module.vpc.vpc_id
  subnet_ids         = module.vpc.private_subnets

  endpoint_public_access       = true
  endpoint_public_access_cidrs = [var.my_ip_cidr]

  enable_cluster_creator_admin_permissions = true
  enabled_log_types                        = ["api", "audit", "authenticator"]
  cloudwatch_log_group_retention_in_days   = 7

  addons = {
    coredns                = {}
    kube-proxy             = {}
    eks-pod-identity-agent = { before_compute = true }
    vpc-cni = {
      before_compute       = true
      configuration_values = jsonencode({ enableNetworkPolicy = "true" })
    }
    metrics-server                  = {}
    amazon-cloudwatch-observability = {}
  }

  eks_managed_node_groups = {
    main = {
      instance_types = [var.node_instance_type]
      min_size       = 2
      desired_size   = 2
      max_size       = 4
      iam_role_additional_policies = {
        cloudwatch = "arn:aws:iam::aws:policy/CloudWatchAgentServerPolicy"
      }
      # Lets the Cluster Autoscaler discover this group and add or remove nodes (2 to 4)
      tags = {
        "k8s.io/cluster-autoscaler/enabled"         = "true"
        "k8s.io/cluster-autoscaler/${var.name}"     = "owned"
      }
    }
  }

  # Read-only human access, limited to the app namespace by k8s/rbac.yaml
  access_entries = {
    developer = {
      principal_arn     = aws_iam_role.developer.arn
      kubernetes_groups = ["chatbot-developers"]
    }
  }
}

resource "aws_iam_role" "developer" {
  name = "${var.name}-developer"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.me.account_id}:root" }
    }]
  })
}

resource "aws_iam_role_policy" "developer" {
  name = "describe-cluster"
  role = aws_iam_role.developer.id
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "eks:DescribeCluster", Resource = module.eks.cluster_arn }]
  })
}

module "lbc_identity" {
  source  = "terraform-aws-modules/eks-pod-identity/aws"
  version = "~> 2.0"

  name                            = "${var.name}-lbc"
  attach_aws_lb_controller_policy = true
  associations = {
    this = { cluster_name = module.eks.cluster_name, namespace = "kube-system", service_account = "aws-load-balancer-controller" }
  }
}

module "eso_identity" {
  source  = "terraform-aws-modules/eks-pod-identity/aws"
  version = "~> 2.0"

  name                           = "${var.name}-eso"
  attach_external_secrets_policy = true
  external_secrets_secrets_manager_arns = [
    "arn:aws:secretsmanager:${var.region}:${data.aws_caller_identity.me.account_id}:secret:chatbot/*"
  ]
  external_secrets_create_permission = false
  associations = {
    this = { cluster_name = module.eks.cluster_name, namespace = "external-secrets", service_account = "external-secrets" }
  }
}

module "autoscaler_identity" {
  source  = "terraform-aws-modules/eks-pod-identity/aws"
  version = "~> 2.0"

  name                              = "${var.name}-autoscaler"
  attach_cluster_autoscaler_policy  = true
  cluster_autoscaler_cluster_names  = [module.eks.cluster_name]
  associations = {
    this = { cluster_name = module.eks.cluster_name, namespace = "kube-system", service_account = "cluster-autoscaler" }
  }
}

# Kyverno reads image signatures from ECR when it checks images at admission
module "kyverno_identity" {
  source  = "terraform-aws-modules/eks-pod-identity/aws"
  version = "~> 2.0"

  name                = "${var.name}-kyverno"
  attach_custom_policy = true
  policy_statements = [{
    sid       = "EcrAuth"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
    }, {
    sid       = "EcrRead"
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability", "ecr:DescribeImages"]
    resources = [aws_ecr_repository.app.arn]
  }]
  associations = {
    this = { cluster_name = module.eks.cluster_name, namespace = "kyverno", service_account = "kyverno-admission-controller" }
  }
}
