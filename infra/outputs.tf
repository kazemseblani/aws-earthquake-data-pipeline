output "bucket_name" {
  value = aws_s3_bucket.data.bucket
}

output "glue_role_arn" {
  value = aws_iam_role.glue.arn
}

output "redshift_role_arn" {
  value = aws_iam_role.redshift.arn
}

output "redshift_workgroup" {
  value = aws_redshiftserverless_workgroup.this.workgroup_name
}

output "glue_workflow" {
  value = aws_glue_workflow.this.name
}