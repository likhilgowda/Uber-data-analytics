# Uber / NYC TLC Star Schema Data Model (`uber_analytics`)

This document describes the BigQuery dimensional warehouse model built by the Mage ETL pipeline (`load -> transform -> export`).

## Star Schema Diagram (dbt-style ERD)

```mermaid
erDiagram
    fact_table ||--o{ datetime_dim : "datetime_id"
    fact_table ||--o{ passenger_count_dim : "passenger_count_id"
    fact_table ||--o{ trip_distance_dim : "trip_distance_id"
    fact_table ||--o{ rate_code_dim : "rate_code_id"
    fact_table ||--o{ payment_type_dim : "payment_type_id"
    fact_table ||--o{ pickup_location_dim : "pickup_location_id"
    fact_table ||--o{ dropoff_location_dim : "dropoff_location_id"

    datetime_dim {
        INT64 datetime_id PK
        TIMESTAMP tpep_pickup_datetime
        TIMESTAMP tpep_dropoff_datetime
        DATE pickup_date
        INT64 pickup_hour
        INT64 pickup_day
        INT64 pickup_month
        INT64 pickup_year
        INT64 pickup_weekday
        STRING pickup_weekday_name
        INT64 dropoff_hour
        INT64 dropoff_day
        INT64 dropoff_month
        INT64 dropoff_year
        INT64 dropoff_weekday
    }

    passenger_count_dim {
        INT64 passenger_count_id PK
        INT64 passenger_count
    }

    trip_distance_dim {
        INT64 trip_distance_id PK
        FLOAT64 trip_distance
    }

    rate_code_dim {
        INT64 rate_code_id PK
        INT64 RatecodeID
        STRING rate_code_name
    }

    payment_type_dim {
        INT64 payment_type_id PK
        INT64 payment_type
        STRING payment_name
    }

    pickup_location_dim {
        INT64 location_id PK
        INT64 LocationID
        STRING Borough
        STRING Zone
        STRING service_zone
    }

    dropoff_location_dim {
        INT64 location_id PK
        INT64 LocationID
        STRING Borough
        STRING Zone
        STRING service_zone
    }

    fact_table {
        INT64 VendorID
        INT64 datetime_id FK
        INT64 passenger_count_id FK
        INT64 trip_distance_id FK
        INT64 rate_code_id FK
        STRING store_and_fwd_flag
        INT64 pickup_location_id FK
        INT64 dropoff_location_id FK
        INT64 payment_type_id FK
        DATE pickup_date "PARTITION BY"
        FLOAT64 fare_amount
        FLOAT64 extra
        FLOAT64 mta_tax
        FLOAT64 tip_amount
        FLOAT64 tolls_amount
        FLOAT64 improvement_surcharge
        FLOAT64 total_amount
        FLOAT64 congestion_surcharge
        FLOAT64 trip_duration_minutes
        FLOAT64 average_speed_mph
    }
```

### Lineage Flow (Text Diagram)

```text
                       +-----------------------+
                       |     datetime_dim      |
                       +-----------+-----------+
                                   |
+---------------------+            |            +-----------------------+
| passenger_count_dim +----+       |       +----+     rate_code_dim     |
+---------------------+    |       |       |    +-----------------------+
                           v       v       v
+---------------------+  +-------------------+  +-----------------------+
|  trip_distance_dim  +->|    fact_table     |<-+   payment_type_dim    |
+---------------------+  +---+-----------+---+  +-----------------------+
                             ^           ^
                             |           |
           +-----------------+--+     +--+------------------+
           | pickup_location_dim|     |dropoff_location_dim |
           +--------------------+     +---------------------+
```

## Grain & Warehouse Design Decisions

- **Fact Table Grain**: One row per validated NYC TLC Yellow Taxi / Uber trip (`VendorID` + pickup/dropoff timestamps + locations + fare breakdown).
- **Partitioning (`fact_table`)**: Daily partitioning on `pickup_date` (`PARTITION BY pickup_date`), allowing Looker Studio date-range filters and analytical queries to prune historical partitions and minimize BigQuery bytes scanned.
- **Clustering (`fact_table`)**: Clustered by `pickup_location_id` (`CLUSTER BY pickup_location_id`), accelerating zone-level aggregations and dashboard zone filters.
- **Data Quality Rules**:
  - Drops rows with null `tpep_pickup_datetime` or `tpep_dropoff_datetime`
  - Deduplicates identical records
  - Removes rows with `passenger_count <= 0`
  - Rejects rows with `fare_amount <= 0`, `trip_distance < 0`, or `trip_duration_minutes <= 0` / `> 1440` (24 hours)
  - Fails the pipeline if rejected rows exceed **5%** of input rows

## Lookup Mappings

### `rate_code_dim`
| `RatecodeID` | `rate_code_name` |
|---:|---|
| 1 | Standard |
| 2 | JFK |
| 3 | Newark |
| 4 | Nassau/Westchester |
| 5 | Negotiated |
| 6 | Group ride |
| Other / Null | Unknown |

### `payment_type_dim`
| `payment_type` | `payment_name` |
|---:|---|
| 1 | Credit card |
| 2 | Cash |
| 3 | No charge |
| 4 | Dispute |
| 5 | Unknown |
| 6 | Voided |
| Other / Null | Unknown |
