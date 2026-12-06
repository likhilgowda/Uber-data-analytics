-- Average Trip Metrics (Fare, Distance, Duration, Speed, Revenue) by Pickup Hour
SELECT
  dt.pickup_hour,
  COUNT(*) AS total_trips,
  ROUND(SUM(f.total_amount), 2) AS total_revenue,
  ROUND(AVG(f.fare_amount), 2) AS avg_fare_amount,
  ROUND(AVG(f.tip_amount), 2) AS avg_tip_amount,
  ROUND(AVG(td.trip_distance), 2) AS avg_trip_distance_miles,
  ROUND(AVG(f.trip_duration_minutes), 2) AS avg_trip_duration_minutes,
  ROUND(AVG(f.average_speed_mph), 2) AS avg_speed_mph
FROM `uber_analytics.fact_table` AS f
INNER JOIN `uber_analytics.datetime_dim` AS dt
  ON f.datetime_id = dt.datetime_id
INNER JOIN `uber_analytics.trip_distance_dim` AS td
  ON f.trip_distance_id = td.trip_distance_id
GROUP BY dt.pickup_hour
ORDER BY dt.pickup_hour ASC;
