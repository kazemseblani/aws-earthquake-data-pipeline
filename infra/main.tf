data "aws_caller_identity" "current" {}

locals {
  bucket_name = "${var.project}-${data.aws_caller_identity.current.account_id}-${var.region}"
}

# --------------------------------------------------------------------------- #
# Storage: one bucket, with raw/ and curated/ prefixes
# --------------------------------------------------------------------------- #
resource "aws_s3_bucket" "data" {
  bucket        = local.bucket_name
  force_destroy = true # lets `terraform destroy` empty the bucket
}

resource "aws_s3_bucket_public_access_block" "data" {
  bucket                  = aws_s3_bucket.data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "bucket_rw" {
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
}

data "aws_iam_policy_document" "bucket_read" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
}

# --------------------------------------------------------------------------- #
# IAM: Glue jobs and Redshift each get only what they need
# --------------------------------------------------------------------------- #
data "aws_iam_policy_document" "glue_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["glue.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "glue" {
  name               = "${var.project}-glue"
  assume_role_policy = data.aws_iam_policy_document.glue_assume.json
}

resource "aws_iam_role_policy_attachment" "glue_service" {
  role       = aws_iam_role.glue.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

resource "aws_iam_role_policy" "glue_bucket" {
  name   = "bucket-access"
  role   = aws_iam_role.glue.id
  policy = data.aws_iam_policy_document.bucket_rw.json
}

data "aws_iam_policy_document" "redshift_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["redshift.amazonaws.com", "redshift-serverless.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "redshift" {
  name               = "${var.project}-redshift"
  assume_role_policy = data.aws_iam_policy_document.redshift_assume.json
}

resource "aws_iam_role_policy" "redshift_bucket" {
  name   = "bucket-read"
  role   = aws_iam_role.redshift.id
  policy = data.aws_iam_policy_document.bucket_read.json
}

# --------------------------------------------------------------------------- #
# Redshift Serverless, capped at the minimum capacity to limit cost
# --------------------------------------------------------------------------- #
resource "aws_redshiftserverless_namespace" "this" {
  namespace_name        = var.project
  db_name               = "earthquakes"
  manage_admin_password = true # password is stored in Secrets Manager, not in code or state
  iam_roles             = [aws_iam_role.redshift.arn]
}

resource "aws_redshiftserverless_workgroup" "this" {
  workgroup_name      = var.project
  namespace_name      = aws_redshiftserverless_namespace.this.namespace_name
  base_capacity       = 8
  max_capacity        = 8
  publicly_accessible = false
}

# --------------------------------------------------------------------------- #
# Cost guardrail
# --------------------------------------------------------------------------- #
resource "aws_budgets_budget" "monthly" {
  name         = "${var.project}-monthly"
  budget_type  = "COST"
  limit_amount = var.monthly_budget_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.budget_email]
  }
}