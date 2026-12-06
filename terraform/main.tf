terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# -----------------------------------------------------------------------------
# Google Cloud Storage Buckets (Standard class for low-cost analytics)
# -----------------------------------------------------------------------------
resource "google_storage_bucket" "uber_raw" {
  name                        = "${var.project_id}-uber-raw"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  force_destroy               = var.force_destroy

  versioning {
    enabled = false
  }

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }
}

resource "google_storage_bucket" "uber_processed" {
  name                        = "${var.project_id}-uber-processed"
  location                    = var.region
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  force_destroy               = var.force_destroy

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type = "Delete"
    }
  }
}

# -----------------------------------------------------------------------------
# BigQuery Dataset
# -----------------------------------------------------------------------------
resource "google_bigquery_dataset" "uber_analytics" {
  dataset_id                 = var.dataset_id
  friendly_name              = "Uber NYC Taxi Analytics"
  description                = "Star schema analytics warehouse for NYC TLC Yellow Taxi / Uber trips."
  location                   = var.bq_location
  delete_contents_on_destroy = var.force_destroy
}

# -----------------------------------------------------------------------------
# Dimension Tables
# -----------------------------------------------------------------------------
resource "google_bigquery_table" "datetime_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "datetime_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "datetime_id", type = "INT64", mode = "REQUIRED" },
    { name = "tpep_pickup_datetime", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "tpep_dropoff_datetime", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "pickup_date", type = "DATE", mode = "REQUIRED" },
    { name = "pickup_hour", type = "INT64", mode = "REQUIRED" },
    { name = "pickup_day", type = "INT64", mode = "REQUIRED" },
    { name = "pickup_month", type = "INT64", mode = "REQUIRED" },
    { name = "pickup_year", type = "INT64", mode = "REQUIRED" },
    { name = "pickup_weekday", type = "INT64", mode = "REQUIRED" },
    { name = "pickup_weekday_name", type = "STRING", mode = "REQUIRED" },
    { name = "dropoff_hour", type = "INT64", mode = "REQUIRED" },
    { name = "dropoff_day", type = "INT64", mode = "REQUIRED" },
    { name = "dropoff_month", type = "INT64", mode = "REQUIRED" },
    { name = "dropoff_year", type = "INT64", mode = "REQUIRED" },
    { name = "dropoff_weekday", type = "INT64", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "passenger_count_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "passenger_count_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "passenger_count_id", type = "INT64", mode = "REQUIRED" },
    { name = "passenger_count", type = "INT64", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "trip_distance_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "trip_distance_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "trip_distance_id", type = "INT64", mode = "REQUIRED" },
    { name = "trip_distance", type = "FLOAT64", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "rate_code_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "rate_code_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "rate_code_id", type = "INT64", mode = "REQUIRED" },
    { name = "RatecodeID", type = "INT64", mode = "REQUIRED" },
    { name = "rate_code_name", type = "STRING", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "payment_type_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "payment_type_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "payment_type_id", type = "INT64", mode = "REQUIRED" },
    { name = "payment_type", type = "INT64", mode = "REQUIRED" },
    { name = "payment_name", type = "STRING", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "pickup_location_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "pickup_location_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "location_id", type = "INT64", mode = "REQUIRED" },
    { name = "LocationID", type = "INT64", mode = "REQUIRED" },
    { name = "Borough", type = "STRING", mode = "REQUIRED" },
    { name = "Zone", type = "STRING", mode = "REQUIRED" },
    { name = "service_zone", type = "STRING", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "dropoff_location_dim" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "dropoff_location_dim"
  deletion_protection = var.deletion_protection

  schema = jsonencode([
    { name = "location_id", type = "INT64", mode = "REQUIRED" },
    { name = "LocationID", type = "INT64", mode = "REQUIRED" },
    { name = "Borough", type = "STRING", mode = "REQUIRED" },
    { name = "Zone", type = "STRING", mode = "REQUIRED" },
    { name = "service_zone", type = "STRING", mode = "REQUIRED" }
  ])
}

# -----------------------------------------------------------------------------
# Fact Table (Partitioned by pickup_date, Clustered by pickup_location_id)
# -----------------------------------------------------------------------------
resource "google_bigquery_table" "fact_table" {
  dataset_id          = google_bigquery_dataset.uber_analytics.dataset_id
  table_id            = "fact_table"
  deletion_protection = var.deletion_protection

  time_partitioning {
    type  = "DAY"
    field = "pickup_date"
  }

  clustering = ["pickup_location_id"]

  schema = jsonencode([
    { name = "VendorID", type = "INT64", mode = "REQUIRED" },
    { name = "datetime_id", type = "INT64", mode = "REQUIRED" },
    { name = "passenger_count_id", type = "INT64", mode = "REQUIRED" },
    { name = "trip_distance_id", type = "INT64", mode = "REQUIRED" },
    { name = "rate_code_id", type = "INT64", mode = "REQUIRED" },
    { name = "store_and_fwd_flag", type = "STRING", mode = "REQUIRED" },
    { name = "pickup_location_id", type = "INT64", mode = "REQUIRED" },
    { name = "dropoff_location_id", type = "INT64", mode = "REQUIRED" },
    { name = "payment_type_id", type = "INT64", mode = "REQUIRED" },
    { name = "pickup_date", type = "DATE", mode = "REQUIRED" },
    { name = "fare_amount", type = "FLOAT64", mode = "REQUIRED" },
    { name = "extra", type = "FLOAT64", mode = "REQUIRED" },
    { name = "mta_tax", type = "FLOAT64", mode = "REQUIRED" },
    { name = "tip_amount", type = "FLOAT64", mode = "REQUIRED" },
    { name = "tolls_amount", type = "FLOAT64", mode = "REQUIRED" },
    { name = "improvement_surcharge", type = "FLOAT64", mode = "REQUIRED" },
    { name = "total_amount", type = "FLOAT64", mode = "REQUIRED" },
    { name = "congestion_surcharge", type = "FLOAT64", mode = "REQUIRED" },
    { name = "trip_duration_minutes", type = "FLOAT64", mode = "REQUIRED" },
    { name = "average_speed_mph", type = "FLOAT64", mode = "REQUIRED" }
  ])
}
