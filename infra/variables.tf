variable "region" {
  type    = string
  default = "ca-central-1"
}

variable "project" {
  type    = string
  default = "aws-earthquake-data-pipeline"
}

variable "budget_email" {
  type        = string
  description = "Email that receives cost alerts."
}

variable "monthly_budget_usd" {
  type    = string
  default = "10"
}