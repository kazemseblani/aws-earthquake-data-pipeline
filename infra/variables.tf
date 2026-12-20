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

variable "schedule_enabled" {
  type        = bool
  default     = false
  description = "Run the workflow daily at 06:00 UTC. Leave false to run it manually."
}