resource "random_password" "db" {
  length  = 32
  special = false
}
resource "random_password" "redis" {
  length  = 32
  special = false
}

resource "aws_security_group" "data" {
  name   = "${var.name}-data"
  vpc_id = module.vpc.vpc_id
}

resource "aws_vpc_security_group_ingress_rule" "data" {
  for_each                     = { postgres = 5432, redis = 6379 }
  security_group_id            = aws_security_group.data.id
  referenced_security_group_id = module.eks.node_security_group_id
  from_port                    = each.value
  to_port                      = each.value
  ip_protocol                  = "tcp"
}

resource "aws_db_instance" "db" {
  identifier              = var.name
  engine                  = "postgres"
  engine_version          = "17"
  instance_class          = "db.t3.micro"
  allocated_storage       = 20
  storage_type            = "gp3"
  storage_encrypted       = true
  db_name                 = "chatbot"
  username                = "chatbot"
  password                = random_password.db.result
  multi_az                = var.db_multi_az
  db_subnet_group_name    = module.vpc.database_subnet_group_name
  vpc_security_group_ids  = [aws_security_group.data.id]
  publicly_accessible     = false
  backup_retention_period = 1
  skip_final_snapshot     = true  # lab only
  deletion_protection     = false # lab only
  apply_immediately       = true
}

resource "aws_elasticache_subnet_group" "cache" {
  name       = var.name
  subnet_ids = module.vpc.database_subnets
}

resource "aws_elasticache_replication_group" "cache" {
  replication_group_id       = var.name
  description                = "chatbot reply cache"
  engine                     = "valkey"
  engine_version             = "8.0"
  node_type                  = "cache.t3.micro"
  num_cache_clusters         = 2
  automatic_failover_enabled = true
  multi_az_enabled           = true
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  auth_token                 = random_password.redis.result
  subnet_group_name          = aws_elasticache_subnet_group.cache.name
  security_group_ids         = [aws_security_group.data.id]
  apply_immediately          = true
}

resource "aws_secretsmanager_secret" "all" {
  for_each                = toset(["prod/app", "dev/openai", "staging/openai", "prod/openai", "alerting"])
  name                    = "chatbot/${each.key}"
  recovery_window_in_days = 0 # lab only: lets you destroy and re-create at once
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.all["prod/app"].id
  secret_string = jsonencode({
    DB_HOST        = aws_db_instance.db.address
    DB_PASSWORD    = random_password.db.result
    REDIS_HOST     = aws_elasticache_replication_group.cache.primary_endpoint_address
    REDIS_PASSWORD = random_password.redis.result
    REDIS_TLS      = "true"
  })
}

# Placeholders. Set real values with the CLI (guide, stage 3); Terraform will not overwrite them.
resource "aws_secretsmanager_secret_version" "openai" {
  for_each      = toset(["dev", "staging", "prod"])
  secret_id     = aws_secretsmanager_secret.all["${each.key}/openai"].id
  secret_string = jsonencode({ OPENAI_API_KEY = "" })
  lifecycle { ignore_changes = [secret_string] }
}
resource "aws_secretsmanager_secret_version" "alerting" {
  secret_id     = aws_secretsmanager_secret.all["alerting"].id
  secret_string = jsonencode({ slack_webhook = "https://example.invalid", gmail_app_password = "unset" })
  lifecycle { ignore_changes = [secret_string] }
}
