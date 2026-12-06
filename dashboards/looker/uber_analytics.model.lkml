connection: "bigquery_uber_analytics"

include: "/views/*.view.lkml"
include: "/dashboards/*.dashboard.lookml"

explore: uber_analytics_dashboard_view {
  label: "Uber NYC TLC Trip Analytics"
  description: "Star-schema joined view over myapplication-f978cfdd.uber_analytics"
}
