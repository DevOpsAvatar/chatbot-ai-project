resource "aws_sns_topic" "alerts" {
  name = "${var.name}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email" # confirm the email AWS sends you
  endpoint  = var.alert_email
}

resource "aws_guardduty_detector" "this" {
  count  = var.enable_guardduty ? 1 : 0
  enable = true
}

resource "aws_guardduty_detector_feature" "eks_audit" {
  count       = var.enable_guardduty ? 1 : 0
  detector_id = aws_guardduty_detector.this[0].id
  name        = "EKS_AUDIT_LOGS"
  status      = "ENABLED"
}

resource "aws_cloudwatch_event_rule" "guardduty" {
  count = var.enable_guardduty ? 1 : 0
  name  = "${var.name}-guardduty"
  event_pattern = jsonencode({
    source      = ["aws.guardduty"]
    detail-type = ["GuardDuty Finding"]
    detail      = { severity = [{ numeric = [">=", 4] }] }
  })
}

resource "aws_cloudwatch_event_target" "guardduty" {
  count = var.enable_guardduty ? 1 : 0
  rule  = aws_cloudwatch_event_rule.guardduty[0].name
  arn   = aws_sns_topic.alerts.arn
}

# ---- Threat detection without GuardDuty: EKS audit-log alarms (Free-plan friendly) ----
locals {
  audit_log_group = module.eks.cloudwatch_log_group_name
  audit_detections = {
    pod-exec = {
      # Newer kubectl opens exec over a WebSocket, which the API server records as verb "get", older clients use "create".
      pattern = "{ ($.objectRef.resource = \"pods\") && ($.objectRef.subresource = \"exec\") && (($.verb = \"create\") || ($.verb = \"get\")) }"
      desc    = "Someone opened a shell (kubectl exec) in a pod"
    }
    secret-read = {
      pattern = "{ ($.objectRef.resource = \"secrets\") && ($.objectRef.namespace = \"chatbot-prod\") && (($.verb = \"get\") || ($.verb = \"list\")) && ($.user.username != \"system:*\") }"
      desc    = "A human or unexpected identity read secrets in chatbot-prod"
    }
    privileged-pod = {
      pattern = "{ ($.objectRef.resource = \"pods\") && ($.verb = \"create\") && ($.requestObject.spec.hostNetwork = true) }"
      desc    = "A pod was created with hostNetwork"
    }
  }
}

resource "aws_cloudwatch_log_metric_filter" "audit" {
  for_each       = local.audit_detections
  name           = "${var.name}-${each.key}"
  log_group_name = local.audit_log_group
  pattern        = each.value.pattern
  metric_transformation {
    name      = "${each.key}-count"
    namespace = "${var.name}/audit"
    value     = "1"
  }
}

resource "aws_cloudwatch_metric_alarm" "audit" {
  for_each            = local.audit_detections
  alarm_name          = "${var.name}-audit-${each.key}"
  alarm_description   = each.value.desc
  namespace           = "${var.name}/audit"
  metric_name         = "${each.key}-count"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  depends_on          = [aws_cloudwatch_log_metric_filter.audit]
}

resource "aws_sns_topic_policy" "alerts" {
  arn = aws_sns_topic.alerts.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowEventBridgePublish"
        Effect    = "Allow"
        Principal = { Service = "events.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.alerts.arn
      },
      {
        Sid       = "AllowCloudWatchAlarmsPublish"
        Effect    = "Allow"
        Principal = { Service = "cloudwatch.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.alerts.arn
        Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.me.account_id } }
      }
    ]
  })
}

resource "aws_budgets_budget" "monthly" {
  name         = "${var.name}-monthly"
  budget_type  = "COST"
  limit_amount = var.monthly_budget_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Track spend BEFORE credits, otherwise credits hide it and no alert fires.
  cost_types {
    include_credit = false
    include_refund = false
  }

  dynamic "notification" {
    for_each = [20, 50, 80]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
