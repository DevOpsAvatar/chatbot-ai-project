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

# --- Staging: a small, separate database and cache so data-layer problems show up before production ---
resource "random_password" "staging_db" {
  length  = 32
  special = false
}
resource "random_password" "staging_redis" {
  length  = 32
  special = false
}

resource "aws_db_instance" "staging" {
  identifier              = "${var.name}-staging"
  engine                  = "postgres"
  engine_version          = "17"
  instance_class          = "db.t3.micro"
  allocated_storage       = 20
  storage_type            = "gp3"
  storage_encrypted       = true
  db_name                 = "chatbot"
  username                = "chatbot"
  password                = random_password.staging_db.result
  multi_az                = false # staging is for behaviour, not for availability
  db_subnet_group_name    = module.vpc.database_subnet_group_name
  vpc_security_group_ids  = [aws_security_group.data.id]
  publicly_accessible     = false
  backup_retention_period = 0
  skip_final_snapshot     = true  # lab only
  deletion_protection     = false # lab only
  apply_immediately       = true
}

resource "aws_elasticache_replication_group" "staging" {
  replication_group_id       = "${var.name}-stg"
  description                = "staging cache (one node)"
  engine                     = "valkey"
  engine_version             = "8.0"
  node_type                  = "cache.t3.micro"
  num_cache_clusters         = 1
  automatic_failover_enabled = false
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  auth_token                 = random_password.staging_redis.result
  subnet_group_name          = aws_elasticache_subnet_group.cache.name
  security_group_ids         = [aws_security_group.data.id]
  apply_immediately          = true
}

# --- Secrets ---
# The app connects as ada_app (rows only). The migrate secret holds the admin login and is mounted
# only into the short migration Job, never into the app pods.
resource "random_password" "app_db" {
  for_each = toset(["staging", "prod"])
  length   = 32
  special  = false
}
resource "random_password" "session" {
  for_each = toset(["dev", "staging", "prod"])
  length   = 48
  special  = false
}

locals {
  data_endpoints = {
    staging = {
      db_host      = aws_db_instance.staging.address
      db_admin_pw  = random_password.staging_db.result
      redis_host   = aws_elasticache_replication_group.staging.primary_endpoint_address
      redis_secret = random_password.staging_redis.result
    }
    prod = {
      db_host      = aws_db_instance.db.address
      db_admin_pw  = random_password.db.result
      redis_host   = aws_elasticache_replication_group.cache.primary_endpoint_address
      redis_secret = random_password.redis.result
    }
  }
}

resource "aws_secretsmanager_secret" "all" {
  for_each                = toset(["dev/app", "staging/app", "prod/app", "staging/migrate", "prod/migrate", "llm", "alerting"])
  name                    = "chatbot/${each.key}"
  recovery_window_in_days = 0 # lab only: lets you destroy and re-create at once
}

resource "aws_secretsmanager_secret_version" "app" {
  for_each  = local.data_endpoints
  secret_id = aws_secretsmanager_secret.all["${each.key}/app"].id
  secret_string = jsonencode({
    DB_HOST        = each.value.db_host
    DB_USER        = "ada_app"
    DB_PASSWORD    = random_password.app_db[each.key].result
    DB_SSLMODE     = "require"
    REDIS_HOST     = each.value.redis_host
    REDIS_PASSWORD = each.value.redis_secret
    REDIS_TLS      = "true"
    SESSION_SECRET = random_password.session[each.key].result
  })
}

# Dev has no database or cache: users and chats live in memory and vanish on restart.
resource "aws_secretsmanager_secret_version" "dev_app" {
  secret_id     = aws_secretsmanager_secret.all["dev/app"].id
  secret_string = jsonencode({ SESSION_SECRET = random_password.session["dev"].result })
}

resource "aws_secretsmanager_secret_version" "migrate" {
  for_each  = local.data_endpoints
  secret_id = aws_secretsmanager_secret.all["${each.key}/migrate"].id
  secret_string = jsonencode({
    DB_HOST             = each.value.db_host
    DB_SSLMODE          = "require"
    MIGRATE_DB_USER     = "chatbot"
    MIGRATE_DB_PASSWORD = each.value.db_admin_pw
    APP_DB_PASSWORD     = random_password.app_db[each.key].result
  })
}

# Free-tier model keys, shared by all environments. Set real values with the CLI (setup guide);
# Terraform will not overwrite them. Add "INVITE_CODE" here to require a code at sign-up.
resource "aws_secretsmanager_secret_version" "llm" {
  secret_id     = aws_secretsmanager_secret.all["llm"].id
  secret_string = jsonencode({ GROQ_API_KEY = "", CEREBRAS_API_KEY = "", MISTRAL_API_KEY = "", NVIDIA_API_KEY = "", OPENROUTER_API_KEY = "" })
  lifecycle { ignore_changes = [secret_string] }
}
resource "aws_secretsmanager_secret_version" "alerting" {
  secret_id     = aws_secretsmanager_secret.all["alerting"].id
  secret_string = jsonencode({ slack_webhook = "https://example.invalid", gmail_app_password = "unset" })
  lifecycle { ignore_changes = [secret_string] }
}
