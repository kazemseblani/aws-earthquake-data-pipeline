# --------------------------------------------------------------------------- #
# Scripts uploaded to S3
# --------------------------------------------------------------------------- #
resource "aws_s3_object" "ingest_script" {
  bucket = aws_s3_bucket.data.id
  key    = "scripts/ingest.py"
  source = "${path.module}/../src/ingest.py"
  etag   = filemd5("${path.module}/../src/ingest.py")
}

resource "aws_s3_object" "transform_script" {
  bucket = aws_s3_bucket.data.id
  key    = "scripts/transform.py"
  source = "${path.module}/../glue_jobs/transform.py"
  etag   = filemd5("${path.module}/../glue_jobs/transform.py")
}

resource "aws_s3_object" "run_sql_script" {
  bucket = aws_s3_bucket.data.id
  key    = "scripts/run_sql.py"
  source = "${path.module}/../src/run_sql.py"
  etag   = filemd5("${path.module}/../src/run_sql.py")
}

resource "aws_s3_object" "sql" {
  for_each = fileset("${path.module}/../sql", "*.sql")
  bucket   = aws_s3_bucket.data.id
  key      = "scripts/sql/${each.value}"
  source   = "${path.module}/../sql/${each.value}"
  etag     = filemd5("${path.module}/../sql/${each.value}")
}

# --------------------------------------------------------------------------- #
# Let the Glue role run SQL through the Redshift Data API
# --------------------------------------------------------------------------- #
data "aws_iam_policy_document" "glue_redshift" {
  statement {
    actions = [
      "redshift-data:BatchExecuteStatement",
      "redshift-data:ExecuteStatement",
      "redshift-data:DescribeStatement",
      "redshift-data:GetStatementResult",
    ]
    resources = ["*"]
  }
  statement {
    actions   = ["redshift-serverless:GetCredentials"]
    resources = [aws_redshiftserverless_workgroup.this.arn]
  }
}

resource "aws_iam_role_policy" "glue_redshift" {
  name   = "redshift-data-api"
  role   = aws_iam_role.glue.id
  policy = data.aws_iam_policy_document.glue_redshift.json
}

# --------------------------------------------------------------------------- #
# Jobs
# --------------------------------------------------------------------------- #
resource "aws_glue_job" "ingest" {
  name         = "${var.project}-ingest"
  role_arn     = aws_iam_role.glue.arn
  glue_version = "3.0"
  max_capacity = 0.0625
  max_retries  = 0
  timeout      = 10

  command {
    name            = "pythonshell"
    python_version  = "3.9"
    script_location = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.ingest_script.key}"
  }

  default_arguments = {
    "--bucket"                    = aws_s3_bucket.data.id
    "--additional-python-modules" = "requests"
  }
}

resource "aws_glue_job" "transform" {
  name              = "${var.project}-transform"
  role_arn          = aws_iam_role.glue.arn
  glue_version      = "5.0"
  worker_type       = "G.1X"
  number_of_workers = 2
  max_retries       = 0
  timeout           = 15

  command {
    name            = "glueetl"
    script_location = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.transform_script.key}"
  }

  default_arguments = {
    "--input"  = "s3://${aws_s3_bucket.data.id}/raw/usgs_earthquakes"
    "--output" = "s3://${aws_s3_bucket.data.id}/curated/earthquakes"
  }
}

resource "aws_glue_job" "load" {
  name         = "${var.project}-load"
  role_arn     = aws_iam_role.glue.arn
  glue_version = "3.0"
  max_capacity = 0.0625
  max_retries  = 0
  timeout      = 20

  command {
    name            = "pythonshell"
    python_version  = "3.9"
    script_location = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.run_sql_script.key}"
  }

  default_arguments = {
    "--workgroup"                 = aws_redshiftserverless_workgroup.this.workgroup_name
    "--database"                  = aws_redshiftserverless_namespace.this.db_name
    "--curated-path"              = "s3://${aws_s3_bucket.data.id}/curated/earthquakes/"
    "--iam-role-arn"              = aws_iam_role.redshift.arn
    "--sql-dir"                   = "."
    "--extra-files"               = join(",", [for o in aws_s3_object.sql : "s3://${aws_s3_bucket.data.id}/${o.key}"])
    "--additional-python-modules" = "boto3>=1.34"
  }
}

# --------------------------------------------------------------------------- #
# Workflow: ingest -> transform -> load + checks
# --------------------------------------------------------------------------- #
resource "aws_glue_workflow" "this" {
  name = var.project
}

resource "aws_glue_trigger" "start" {
  name          = "${var.project}-start"
  workflow_name = aws_glue_workflow.this.name
  type          = var.schedule_enabled ? "SCHEDULED" : "ON_DEMAND"
  schedule      = var.schedule_enabled ? "cron(0 6 * * ? *)" : null

  actions {
    job_name = aws_glue_job.ingest.name
  }
}

resource "aws_glue_trigger" "after_ingest" {
  name          = "${var.project}-after-ingest"
  workflow_name = aws_glue_workflow.this.name
  type          = "CONDITIONAL"

  predicate {
    conditions {
      job_name = aws_glue_job.ingest.name
      state    = "SUCCEEDED"
    }
  }

  actions {
    job_name = aws_glue_job.transform.name
  }
}

resource "aws_glue_trigger" "after_transform" {
  name          = "${var.project}-after-transform"
  workflow_name = aws_glue_workflow.this.name
  type          = "CONDITIONAL"

  predicate {
    conditions {
      job_name = aws_glue_job.transform.name
      state    = "SUCCEEDED"
    }
  }

  actions {
    job_name = aws_glue_job.load.name
  }
}