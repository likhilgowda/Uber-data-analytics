-- Top 10 Pickup Zones by Trip Volume and Total Revenue
SELECT
  pl.LocationID,
  pl.Borough,
  pl.Zone AS pickup_zone,
  pl.service_zone,
  COUNT(*) AS total_trips,
  ROUND(SUM(f.total_amount), 2) AS total_revenue,
  ROUND(AVG(f.fare_amount), 2) AS avg_fare_amount,
  ROUND(AVG(td.trip_distance), 2) AS avg_trip_distance_miles,
  ROUND(AVG(f.trip_duration_minutes), 2) AS avg_duration_minutes
FROM `uber_analytics.fact_table` AS f
INNER JOIN `uber_analytics.pickup_location_dim` AS pl
  ON f.pickup_location_id = pl.location_id
INNER JOIN `uber_analytics.trip_distance_dim` AS td
  ON f.trip_distance_id = td.trip_distance_id
GROUP BY
  pl.LocationID,
  pl.Borough,
  pl.Zone,
  pl.service_zone
ORDER BY total_trips DESC, total_revenue DESC
LIMIT 10;
