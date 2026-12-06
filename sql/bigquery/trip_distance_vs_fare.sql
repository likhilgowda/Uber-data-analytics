-- Trip Distance vs Fare Amount Analysis Across Distance Buckets and Rate Codes
WITH bucketed_trips AS (
  SELECT
    CASE
      WHEN td.trip_distance < 1.0 THEN '0 - 1 mi'
      WHEN td.trip_distance < 3.0 THEN '1 - 3 mi'
      WHEN td.trip_distance < 5.0 THEN '3 - 5 mi'
      WHEN td.trip_distance < 10.0 THEN '5 - 10 mi'
      WHEN td.trip_distance < 20.0 THEN '10 - 20 mi'
      ELSE '20+ mi'
    END AS distance_bucket,
    CASE
      WHEN td.trip_distance < 1.0 THEN 1
      WHEN td.trip_distance < 3.0 THEN 2
      WHEN td.trip_distance < 5.0 THEN 3
      WHEN td.trip_distance < 10.0 THEN 4
      WHEN td.trip_distance < 20.0 THEN 5
      ELSE 6
    END AS bucket_order,
    td.trip_distance,
    f.fare_amount,
    f.total_amount,
    f.trip_duration_minutes,
    rc.rate_code_name
  FROM `uber_analytics.fact_table` AS f
  INNER JOIN `uber_analytics.trip_distance_dim` AS td
    ON f.trip_distance_id = td.trip_distance_id
  INNER JOIN `uber_analytics.rate_code_dim` AS rc
    ON f.rate_code_id = rc.rate_code_id
)
SELECT
  distance_bucket,
  COUNT(*) AS total_trips,
  ROUND(AVG(trip_distance), 2) AS avg_distance_miles,
  ROUND(AVG(fare_amount), 2) AS avg_fare_amount,
  ROUND(AVG(total_amount), 2) AS avg_total_amount,
  ROUND(SAFE_DIVIDE(SUM(fare_amount), NULLIF(SUM(trip_distance), 0)), 2) AS fare_per_mile,
  ROUND(AVG(trip_duration_minutes), 2) AS avg_duration_minutes,
  ROUND(CORR(trip_distance, fare_amount), 4) AS distance_fare_correlation
FROM bucketed_trips
GROUP BY distance_bucket, bucket_order
ORDER BY bucket_order ASC;
