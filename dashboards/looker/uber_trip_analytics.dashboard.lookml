- dashboard: uber_trip_analytics
  title: Uber / NYC TLC Trip Analytics
  layout: newspaper
  preferred_viewer: dashboards-next

  filters:
  - name: Pickup Date Range
    title: Pickup Date Range
    type: field_filter
    default_value: 2023/01/01 to 2023/01/31
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    field: uber_analytics_dashboard_view.pickup_date

  - name: Pickup Zone
    title: Pickup Zone
    type: field_filter
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    field: uber_analytics_dashboard_view.pickup_zone

  - name: Payment Type
    title: Payment Type
    type: field_filter
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    field: uber_analytics_dashboard_view.payment_name

  elements:
  - title: Total Trips
    name: Total Trips
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: single_value
    fields: [uber_analytics_dashboard_view.total_trips]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 0
    col: 0
    width: 6
    height: 3

  - title: Total Revenue
    name: Total Revenue
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: single_value
    fields: [uber_analytics_dashboard_view.total_revenue]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 0
    col: 6
    width: 6
    height: 3

  - title: Avg Fare
    name: Avg Fare
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: single_value
    fields: [uber_analytics_dashboard_view.avg_fare]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 0
    col: 12
    width: 6
    height: 3

  - title: Avg Trip Distance (mi)
    name: Avg Trip Distance (mi)
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: single_value
    fields: [uber_analytics_dashboard_view.avg_trip_distance]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 0
    col: 18
    width: 6
    height: 3

  - title: Revenue by Payment Type
    name: Revenue by Payment Type
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: looker_pie
    fields: [uber_analytics_dashboard_view.payment_name, uber_analytics_dashboard_view.total_revenue]
    sorts: [uber_analytics_dashboard_view.total_revenue desc]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 3
    col: 0
    width: 12
    height: 6

  - title: Trips by Hour of Day
    name: Trips by Hour of Day
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: looker_line
    fields: [uber_analytics_dashboard_view.pickup_hour, uber_analytics_dashboard_view.day_type, uber_analytics_dashboard_view.total_trips]
    pivots: [uber_analytics_dashboard_view.day_type]
    sorts: [uber_analytics_dashboard_view.pickup_hour asc]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 3
    col: 12
    width: 12
    height: 6

  - title: Top 10 Pickup Zones
    name: Top 10 Pickup Zones
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: looker_bar
    fields: [uber_analytics_dashboard_view.pickup_zone, uber_analytics_dashboard_view.total_trips]
    sorts: [uber_analytics_dashboard_view.total_trips desc]
    limit: 10
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 9
    col: 0
    width: 12
    height: 6

  - title: Trips by Weekday
    name: Trips by Weekday
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: looker_column
    fields: [uber_analytics_dashboard_view.pickup_weekday_name, uber_analytics_dashboard_view.total_trips]
    sorts: [uber_analytics_dashboard_view.pickup_weekday_name]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 9
    col: 12
    width: 12
    height: 6

  - title: Fare vs Trip Distance
    name: Fare vs Trip Distance
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: looker_scatter
    fields: [uber_analytics_dashboard_view.trip_distance, uber_analytics_dashboard_view.fare_amount, uber_analytics_dashboard_view.rate_code_name]
    limit: 5000
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 15
    col: 0
    width: 12
    height: 6

  - title: Revenue by Rate Code
    name: Revenue by Rate Code
    model: uber_analytics
    explore: uber_analytics_dashboard_view
    type: looker_column
    fields: [uber_analytics_dashboard_view.rate_code_name, uber_analytics_dashboard_view.total_revenue]
    sorts: [uber_analytics_dashboard_view.total_revenue desc]
    listen:
      Pickup Date Range: uber_analytics_dashboard_view.pickup_date
      Pickup Zone: uber_analytics_dashboard_view.pickup_zone
      Payment Type: uber_analytics_dashboard_view.payment_name
    row: 15
    col: 12
    width: 12
    height: 6
