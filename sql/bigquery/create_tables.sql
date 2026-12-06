-- BigQuery Standard SQL DDL for Uber / NYC TLC Star Schema
-- Dataset: uber_analytics

CREATE SCHEMA IF NOT EXISTS `uber_analytics`
OPTIONS (
  location = 'US',
  description = 'Star schema analytics warehouse for NYC TLC Yellow Taxi / Uber trips.'
);

CREATE TABLE IF NOT EXISTS `uber_analytics.datetime_dim` (
  datetime_id INT64 NOT NULL,
  tpep_pickup_datetime TIMESTAMP NOT NULL,
  tpep_dropoff_datetime TIMESTAMP NOT NULL,
  pickup_date DATE NOT NULL,
  pickup_hour INT64 NOT NULL,
  pickup_day INT64 NOT NULL,
  pickup_month INT64 NOT NULL,
  pickup_year INT64 NOT NULL,
  pickup_weekday INT64 NOT NULL,
  pickup_weekday_name STRING NOT NULL,
  dropoff_hour INT64 NOT NULL,
  dropoff_day INT64 NOT NULL,
  dropoff_month INT64 NOT NULL,
  dropoff_year INT64 NOT NULL,
  dropoff_weekday INT64 NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.passenger_count_dim` (
  passenger_count_id INT64 NOT NULL,
  passenger_count INT64 NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.trip_distance_dim` (
  trip_distance_id INT64 NOT NULL,
  trip_distance FLOAT64 NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.rate_code_dim` (
  rate_code_id INT64 NOT NULL,
  RatecodeID INT64 NOT NULL,
  rate_code_name STRING NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.payment_type_dim` (
  payment_type_id INT64 NOT NULL,
  payment_type INT64 NOT NULL,
  payment_name STRING NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.pickup_location_dim` (
  location_id INT64 NOT NULL,
  LocationID INT64 NOT NULL,
  Borough STRING NOT NULL,
  Zone STRING NOT NULL,
  service_zone STRING NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.dropoff_location_dim` (
  location_id INT64 NOT NULL,
  LocationID INT64 NOT NULL,
  Borough STRING NOT NULL,
  Zone STRING NOT NULL,
  service_zone STRING NOT NULL
);

CREATE TABLE IF NOT EXISTS `uber_analytics.fact_table` (
  VendorID INT64 NOT NULL,
  datetime_id INT64 NOT NULL,
  passenger_count_id INT64 NOT NULL,
  trip_distance_id INT64 NOT NULL,
  rate_code_id INT64 NOT NULL,
  store_and_fwd_flag STRING NOT NULL,
  pickup_location_id INT64 NOT NULL,
  dropoff_location_id INT64 NOT NULL,
  payment_type_id INT64 NOT NULL,
  pickup_date DATE NOT NULL,
  fare_amount FLOAT64 NOT NULL,
  extra FLOAT64 NOT NULL,
  mta_tax FLOAT64 NOT NULL,
  tip_amount FLOAT64 NOT NULL,
  tolls_amount FLOAT64 NOT NULL,
  improvement_surcharge FLOAT64 NOT NULL,
  total_amount FLOAT64 NOT NULL,
  congestion_surcharge FLOAT64 NOT NULL,
  trip_duration_minutes FLOAT64 NOT NULL,
  average_speed_mph FLOAT64 NOT NULL
)
PARTITION BY pickup_date
CLUSTER BY pickup_location_id
OPTIONS (
  description = 'Trip-level fact table partitioned by pickup_date and clustered by pickup_location_id.'
);
