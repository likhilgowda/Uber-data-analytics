view: uber_analytics_dashboard_view {
  sql_table_name: `myapplication-f978cfdd.uber_analytics.uber_analytics_dashboard_view` ;;

  dimension_group: pickup {
    type: time
    timeframes: [raw, time, date, week, month, year, hour_of_day, day_of_week]
    sql: ${TABLE}.tpep_pickup_datetime ;;
  }

  dimension: pickup_date {
    type: date
    sql: ${TABLE}.pickup_date ;;
  }

  dimension: pickup_hour {
    type: number
    sql: ${TABLE}.pickup_hour ;;
  }

  dimension: pickup_weekday {
    type: number
    sql: ${TABLE}.pickup_weekday ;;
  }

  dimension: pickup_weekday_name {
    type: string
    order_by_field: pickup_weekday
    sql: ${TABLE}.pickup_weekday_name ;;
  }

  dimension: day_type {
    type: string
    sql: CASE WHEN ${TABLE}.pickup_weekday IN (5, 6) THEN 'Weekend' ELSE 'Weekday' END ;;
  }

  dimension: pickup_borough {
    type: string
    sql: ${TABLE}.pickup_borough ;;
  }

  dimension: pickup_zone {
    type: string
    sql: ${TABLE}.pickup_zone ;;
  }

  dimension: dropoff_zone {
    type: string
    sql: ${TABLE}.dropoff_zone ;;
  }

  dimension: payment_name {
    type: string
    sql: ${TABLE}.payment_name ;;
  }

  dimension: rate_code_name {
    type: string
    sql: ${TABLE}.rate_code_name ;;
  }

  dimension: trip_distance {
    type: number
    sql: ${TABLE}.trip_distance ;;
  }

  dimension: fare_amount {
    type: number
    sql: ${TABLE}.fare_amount ;;
  }

  dimension: total_amount {
    type: number
    sql: ${TABLE}.total_amount ;;
  }

  measure: total_trips {
    type: count
    value_format_name: decimal_0
  }

  measure: total_revenue {
    type: sum
    sql: ${TABLE}.total_amount ;;
    value_format_name: usd
  }

  measure: avg_fare {
    type: average
    sql: ${TABLE}.fare_amount ;;
    value_format_name: usd
  }

  measure: avg_trip_distance {
    type: average
    sql: ${TABLE}.trip_distance ;;
    value_format_name: decimal_2
  }

  measure: avg_tip_pct {
    type: number
    sql: SAFE_DIVIDE(SUM(${TABLE}.tip_amount), NULLIF(SUM(${TABLE}.fare_amount), 0)) ;;
    value_format_name: percent_1
  }
}
