-- Peak Hours Demand & Revenue: Weekday (Mon-Fri) vs Weekend (Sat-Sun)
-- Note: Pandas dt.weekday encodes Monday=0 .. Friday=4, Saturday=5, Sunday=6.
SELECT
  dt.pickup_hour,
  CASE
    WHEN dt.pickup_weekday IN (5, 6) THEN 'Weekend'
    ELSE 'Weekday'
  END AS day_type,
  COUNT(*) AS total_trips,
  ROUND(SUM(f.total_amount), 2) AS total_revenue,
  ROUND(AVG(f.fare_amount), 2) AS avg_fare_amount,
  ROUND(AVG(f.trip_duration_minutes), 2) AS avg_duration_minutes,
  ROUND(AVG(f.average_speed_mph), 2) AS avg_speed_mph
FROM `uber_analytics.fact_table` AS f
INNER JOIN `uber_analytics.datetime_dim` AS dt
  ON f.datetime_id = dt.datetime_id
GROUP BY
  dt.pickup_hour,
  day_type
ORDER BY
  day_type ASC,
  dt.pickup_hour ASC;
