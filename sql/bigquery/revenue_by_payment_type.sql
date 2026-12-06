-- Revenue, Tip Behavior, and Trip Share by Payment Type
SELECT
  pt.payment_type,
  pt.payment_name,
  COUNT(*) AS total_trips,
  ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS trip_share_pct,
  ROUND(SUM(f.total_amount), 2) AS total_revenue,
  ROUND(SUM(f.total_amount) * 100.0 / SUM(SUM(f.total_amount)) OVER (), 2) AS revenue_share_pct,
  ROUND(AVG(f.fare_amount), 2) AS avg_fare_amount,
  ROUND(AVG(f.tip_amount), 2) AS avg_tip_amount,
  ROUND(SAFE_DIVIDE(SUM(f.tip_amount), SUM(f.fare_amount)) * 100.0, 2) AS avg_tip_pct
FROM `uber_analytics.fact_table` AS f
INNER JOIN `uber_analytics.payment_type_dim` AS pt
  ON f.payment_type_id = pt.payment_type_id
GROUP BY
  pt.payment_type,
  pt.payment_name
ORDER BY total_revenue DESC;
