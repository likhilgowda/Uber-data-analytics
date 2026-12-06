variable "project_id" {
  description = "Google Cloud Project ID where GCS buckets and BigQuery resources are created."
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Storage buckets."
  type        = string
  default     = "us-central1"
}

variable "bq_location" {
  description = "BigQuery dataset location (e.g., US, EU, or regional like us-central1)."
  type        = string
  default     = "US"
}

variable "dataset_id" {
  description = "BigQuery dataset ID for the star schema."
  type        = string
  default     = "uber_analytics"
}

variable "force_destroy" {
  description = "Allow Terraform destroy to delete non-empty buckets and dataset tables in dev."
  type        = bool
  default     = true
}

variable "deletion_protection" {
  description = "Protect BigQuery tables from accidental deletion."
  type        = bool
  default     = false
}
