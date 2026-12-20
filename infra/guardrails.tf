# Hard cap: deactivates Redshift compute after 10 RPU-hours in a month.
resource "aws_redshiftserverless_usage_limit" "compute" {
  resource_arn  = aws_redshiftserverless_workgroup.this.arn
  usage_type    = "serverless-compute"
  amount        = 10
  period        = "monthly"
  breach_action = "deactivate"
}