output "raw_bucket_name" {
  description = "GCS bucket storing raw NYC TLC CSV files."
  value       = google_storage_bucket.uber_raw.name
}

output "raw_bucket_url" {
  description = "GCS URI for the raw bucket."
  value       = google_storage_bucket.uber_raw.url
}

output "processed_bucket_name" {
  description = "GCS bucket for processed staging artifacts."
  value       = google_storage_bucket.uber_processed.name
}

output "bigquery_dataset_id" {
  description = "BigQuery dataset hosting the Uber star schema."
  value       = google_bigquery_dataset.uber_analytics.dataset_id
}

output "bigquery_fact_table_id" {
  description = "Fully qualified BigQuery fact_table ID."
  value       = "${var.project_id}.${google_bigquery_dataset.uber_analytics.dataset_id}.${google_bigquery_table.fact_table.table_id}"
}
