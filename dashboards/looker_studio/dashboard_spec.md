# Looker Studio Dashboard Specification

This specification defines the **Uber / NYC TLC Trip Analytics Dashboard** backed by the BigQuery `uber_analytics` star schema. A machine-readable companion spec is available in [`dashboard_spec.json`](./dashboard_spec.json).

---

## 1. BigQuery Connection

- **Connector**: Google BigQuery (`My Projects` -> `<GCP_PROJECT_ID>` -> Custom Query)
- **Billing / Execution**: On-demand queries (partition pruning via `pickup_date`, clustering via `pickup_location_id`)
- **Date Range Dimension**: `pickup_date` (`DATE`)

### Recommended Custom SQL Data Source

```sql
SELECT
  f.VendorID,
  f.pickup_date,
  dt.tpep_pickup_datetime,
  dt.tpep_dropoff_datetime,
  dt.pickup_hour,
  dt.pickup_day,
  dt.pickup_month,
  dt.pickup_year,
  dt.pickup_weekday,
  dt.pickup_weekday_name,
  pc.passenger_count,
  td.trip_distance,
  rc.RatecodeID,
  rc.rate_code_name,
  pt.payment_type,
  pt.payment_name,
  pl.LocationID AS pickup_location_id,
  pl.Borough AS pickup_borough,
  pl.Zone AS pickup_zone,
  pl.service_zone AS pickup_service_zone,
  dl.LocationID AS dropoff_location_id,
  dl.Borough AS dropoff_borough,
  dl.Zone AS dropoff_zone,
  f.store_and_fwd_flag,
  f.fare_amount,
  f.extra,
  f.mta_tax,
  f.tip_amount,
  f.tolls_amount,
  f.improvement_surcharge,
  f.total_amount,
  f.congestion_surcharge,
  f.trip_duration_minutes,
  f.average_speed_mph
FROM `uber_analytics.fact_table` AS f
INNER JOIN `uber_analytics.datetime_dim` AS dt
  ON f.datetime_id = dt.datetime_id
INNER JOIN `uber_analytics.passenger_count_dim` AS pc
  ON f.passenger_count_id = pc.passenger_count_id
INNER JOIN `uber_analytics.trip_distance_dim` AS td
  ON f.trip_distance_id = td.trip_distance_id
INNER JOIN `uber_analytics.rate_code_dim` AS rc
  ON f.rate_code_id = rc.rate_code_id
INNER JOIN `uber_analytics.payment_type_dim` AS pt
  ON f.payment_type_id = pt.payment_type_id
INNER JOIN `uber_analytics.pickup_location_dim` AS pl
  ON f.pickup_location_id = pl.location_id
INNER JOIN `uber_analytics.dropoff_location_dim` AS dl
  ON f.dropoff_location_id = dl.location_id
```

---

## 2. Calculated Fields

| Field Name | Formula | Type |
|---|---|---|
| `Total Trips` | `COUNT(tpep_pickup_datetime)` | Number |
| `Total Revenue` | `SUM(total_amount)` | Currency (USD) |
| `Avg Fare` | `AVG(fare_amount)` | Currency (USD) |
| `Avg Trip Distance` | `AVG(trip_distance)` | Number (2 decimals) |
| `Tip Percentage` | `SUM(tip_amount) / NULLIF(SUM(fare_amount), 0)` | Percent |
| `Revenue per Mile` | `SUM(total_amount) / NULLIF(SUM(trip_distance), 0)` | Currency (USD) |
| `Day Type` | `CASE WHEN pickup_weekday IN (5, 6) THEN "Weekend" ELSE "Weekday" END` | Text |

---

## 3. Global Dashboard Filters (Report-Level Controls)

1. **Date Range Control**: Bound to `pickup_date` (takes direct advantage of BigQuery daily partitioning).
2. **Drop-down List — Pickup Zone**: Bound to `pickup_zone` (multi-select enabled, clustered via `pickup_location_id`).
3. **Drop-down List — Payment Type**: Bound to `payment_name` (multi-select enabled).

---

## 4. Dashboard Visuals (7 Charts)

| # | Visual Title | Chart Type | Dimensions / Axes | Metrics | Configuration |
|---|---|---|---|---|---|
| 1 | **Executive KPI Summary** | 4 Scorecard (KPI) Cards | — | `Total Trips`, `Total Revenue`, `Avg Fare`, `Avg Trip Distance` | Compact numbers for trips, USD currency for revenue/fare, `mi` suffix for distance |
| 2 | **Revenue by Payment Type** | Pie Chart | `payment_name` | `Total Revenue` | Sorted descending by `Total Revenue`, percentage labels enabled |
| 3 | **Trips by Hour of Day** | Line Chart | `pickup_hour` (Breakdown: `Day Type`) | `Total Trips` | X-axis sorted ascending (`0` to `23`) |
| 4 | **Top 10 Pickup Zones** | Horizontal Bar Chart | `pickup_zone` | `Total Trips` | Sorted descending, Bars = `10` |
| 5 | **Trips by Weekday** | Vertical Bar Chart | `pickup_weekday_name` | `Total Trips` | Sorted ascending by `MIN(pickup_weekday)` (Mon -> Sun) |
| 6 | **Fare vs Trip Distance** | Scatter Plot | X: `trip_distance`, Y: `fare_amount`, Color: `rate_code_name` | Bubble size: `total_amount` | Turn off aggregation on X/Y or plot by `datetime_id` with `AVG` |
| 7 | **Revenue by Rate Code** | Vertical Bar Chart | `rate_code_name` | `Total Revenue` | Sorted descending by `Total Revenue` |

---

## 5. Step-by-Step Import & Build Instructions in Looker Studio

1. Open [Looker Studio](https://lookerstudio.google.com/) and sign in with the Google account that has **BigQuery Data Viewer** and **BigQuery Job User** permissions on your GCP project.
2. Click **Create** -> **Report**.
3. In the **Add data to report** panel, select **BigQuery**.
4. Choose **Custom Query**, select your billing project (`<GCP_PROJECT_ID>`), paste the Custom SQL from Section 1 (replacing `uber_analytics` with `<GCP_PROJECT_ID>.uber_analytics` if needed), and check **Enable date range parameters** if desired -> click **Add**.
5. In the **Data** pane (right sidebar), click **Add a field** -> **Add calculated field** for each formula in Section 2 (`Total Trips`, `Total Revenue`, `Avg Fare`, `Avg Trip Distance`, `Tip Percentage`, `Revenue per Mile`, `Day Type`).
6. Add the 3 report-level filter controls from **Add a control** (top toolbar):
   - **Date range control** (`pickup_date`)
   - **Drop-down list** (`pickup_zone`)
   - **Drop-down list** (`payment_name`)
   Right-click each control -> **Make report-level**.
7. Add the 7 visuals from **Add a chart** following the exact layout and fields in Section 4 (and [`dashboard_spec.json`](./dashboard_spec.json)):
   - Row 1: 4 **Scorecards** (`Total Trips`, `Total Revenue`, `Avg Fare`, `Avg Trip Distance`)
   - Row 2: **Pie chart** (`Revenue by Payment Type`) + **Line chart** (`Trips by Hour of Day`)
   - Row 3: **Bar chart** (`Top 10 Pickup Zones`, limit 10) + **Column chart** (`Trips by Weekday`)
   - Row 4: **Scatter chart** (`Fare vs Trip Distance`) + **Column chart** (`Revenue by Rate Code`)
8. Click **View** to test cross-filtering across date range, pickup zone, and payment type, then **Share** as needed.
