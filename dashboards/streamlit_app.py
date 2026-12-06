"""Interactive Uber / NYC TLC Analytics Dashboard backed by Google BigQuery.

Connects directly to `uber_analytics.uber_analytics_dashboard_view` in BigQuery
and renders the 7 visuals and 3 filters defined in `dashboards/looker_studio/dashboard_spec.md`.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any, Tuple

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

logger = logging.getLogger("dashboards.streamlit_app")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

st.set_page_config(
    page_title="Uber NYC TLC Analytics Dashboard",
    page_icon="🚕",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
    [data-testid="stMetric"] {
        background-color: #161B22;
        border: 1px solid #30363D;
        border-radius: 10px;
        padding: 14px 18px;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

WEEKDAY_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


@st.cache_data(ttl=600, show_spinner="Loading analytics data...")
def load_dashboard_data() -> Tuple[pd.DataFrame, str]:
    """Load the joined star-schema dataset from BigQuery (with local CSV fallback)."""
    project_id = os.getenv("GCP_PROJECT_ID", "myapplication-f978cfdd").strip()
    dataset_id = os.getenv("BIGQUERY_DATASET", "uber_analytics").strip()
    use_local = os.getenv("USE_LOCAL_DATA", "false").strip().lower() == "true"

    bq_credentials = None
    try:
        if "GCP_PROJECT_ID" in st.secrets:
            project_id = str(st.secrets["GCP_PROJECT_ID"]).strip()
        if "BIGQUERY_DATASET" in st.secrets:
            dataset_id = str(st.secrets["BIGQUERY_DATASET"]).strip()
        if "gcp_service_account" in st.secrets:
            from google.oauth2 import service_account

            bq_credentials = service_account.Credentials.from_service_account_info(
                dict(st.secrets["gcp_service_account"])
            )
            use_local = False
    except Exception:
        pass

    if not use_local:
        try:
            from google.cloud import bigquery

            client = bigquery.Client(
                project=project_id,
                credentials=bq_credentials,
                location="US",
            )
            query = f"""
            SELECT
                VendorID,
                pickup_date,
                tpep_pickup_datetime,
                tpep_dropoff_datetime,
                pickup_hour,
                pickup_day,
                pickup_month,
                pickup_year,
                pickup_weekday,
                pickup_weekday_name,
                passenger_count,
                trip_distance,
                RatecodeID,
                rate_code_name,
                payment_type,
                payment_name,
                pickup_location_id,
                pickup_borough,
                pickup_zone,
                pickup_service_zone,
                dropoff_location_id,
                dropoff_borough,
                dropoff_zone,
                fare_amount,
                extra,
                mta_tax,
                tip_amount,
                tolls_amount,
                improvement_surcharge,
                total_amount,
                congestion_surcharge,
                trip_duration_minutes,
                average_speed_mph
            FROM `{project_id}.{dataset_id}.uber_analytics_dashboard_view`
            """
            rows = [dict(row) for row in client.query(query).result()]
            if rows:
                df = pd.DataFrame(rows)
                df["pickup_date"] = pd.to_datetime(df["pickup_date"]).dt.date
                df["day_type"] = df["pickup_weekday"].apply(
                    lambda d: "Weekend" if d in (5, 6) else "Weekday"
                )
                return (
                    df,
                    f"Live BigQuery (`{project_id}.{dataset_id}.uber_analytics_dashboard_view`)",
                )
        except Exception:
            pass

    try:
        from src.transform.transformer import transform_uber_data
    except ImportError:
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "uber_src_transform_transformer",
            PROJECT_ROOT / "src" / "transform" / "transformer.py",
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        transform_uber_data = mod.transform_uber_data

    raw_df = pd.read_csv(PROJECT_ROOT / "data" / "uber_data.csv")
    zone_df = pd.read_csv(PROJECT_ROOT / "data" / "taxi_zone_lookup.csv")
    tables = transform_uber_data(raw_df, zone_df)

    fact = tables["fact_table"]
    df = (
        fact.merge(tables["datetime_dim"], on=["datetime_id", "pickup_date"], how="left")
        .merge(tables["passenger_count_dim"], on="passenger_count_id", how="left")
        .merge(tables["trip_distance_dim"], on="trip_distance_id", how="left")
        .merge(tables["rate_code_dim"], on="rate_code_id", how="left")
        .merge(tables["payment_type_dim"], on="payment_type_id", how="left")
        .merge(
            tables["pickup_location_dim"].rename(
                columns={
                    "location_id": "pickup_location_id",
                    "Borough": "pickup_borough",
                    "Zone": "pickup_zone",
                    "service_zone": "pickup_service_zone",
                }
            )[["pickup_location_id", "pickup_borough", "pickup_zone", "pickup_service_zone"]],
            on="pickup_location_id",
            how="left",
        )
        .merge(
            tables["dropoff_location_dim"].rename(
                columns={
                    "location_id": "dropoff_location_id",
                    "Borough": "dropoff_borough",
                    "Zone": "dropoff_zone",
                }
            )[["dropoff_location_id", "dropoff_borough", "dropoff_zone"]],
            on="dropoff_location_id",
            how="left",
        )
    )
    df["pickup_date"] = pd.to_datetime(df["pickup_date"]).dt.date
    df["day_type"] = df["pickup_weekday"].apply(
        lambda d: "Weekend" if d in (5, 6) else "Weekday"
    )
    return df, "Local CSV (`data/uber_data.csv`)"


def _normalize_date_range(
    selection: Any, min_date: date, max_date: date
) -> Tuple[date, date]:
    """Normalize `st.date_input` return values (single date, 1-tuple, or 2-tuple)."""
    if isinstance(selection, (tuple, list)):
        if len(selection) >= 2:
            start_dt = pd.to_datetime(selection[0]).date()
            end_dt = pd.to_datetime(selection[1]).date()
            return (start_dt, end_dt) if start_dt <= end_dt else (end_dt, start_dt)
        if len(selection) == 1:
            single = pd.to_datetime(selection[0]).date()
            return single, single
        return min_date, max_date
    if selection is None:
        return min_date, max_date
    single = pd.to_datetime(selection).date()
    return single, single


def _render_dashboard() -> None:
    """Render the interactive dashboard."""
    df, source_label = load_dashboard_data()
    df["pickup_date"] = pd.to_datetime(df["pickup_date"]).dt.date

    st.title("🚕 Uber / NYC TLC Trip Analytics Dashboard")
    st.caption(f"Data source: {source_label}")

    # -------------------------------------------------------------------------
    # Sidebar Filters (Date Range, Pickup Zone, Payment Type)
    # -------------------------------------------------------------------------
    st.sidebar.header("Filters")
    min_date = df["pickup_date"].min()
    max_date = df["pickup_date"].max()
    date_selection = st.sidebar.date_input(
        "Pickup Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    start_date, end_date = _normalize_date_range(date_selection, min_date, max_date)

    zones = sorted(df["pickup_zone"].dropna().unique().tolist())
    selected_zones = st.sidebar.multiselect(
        "Pickup Zone", options=zones, default=[], placeholder="All Zones"
    )

    payments = sorted(df["payment_name"].dropna().unique().tolist())
    selected_payments = st.sidebar.multiselect(
        "Payment Type", options=payments, default=[], placeholder="All Payment Types"
    )

    filtered = df[
        (df["pickup_date"] >= start_date) & (df["pickup_date"] <= end_date)
    ].copy()
    if selected_zones:
        filtered = filtered[filtered["pickup_zone"].isin(selected_zones)]
    if selected_payments:
        filtered = filtered[filtered["payment_name"].isin(selected_payments)]

    if filtered.empty:
        st.info("No trips match the selected filters. Broaden your filter selection.")
        return

    # -------------------------------------------------------------------------
    # Visual 1: 4 Executive KPI Cards
    # -------------------------------------------------------------------------
    total_trips = len(filtered)
    total_revenue = float(filtered["total_amount"].sum())
    avg_fare = float(filtered["fare_amount"].mean())
    avg_distance = float(filtered["trip_distance"].mean())
    tip_pct = (
        float(filtered["tip_amount"].sum()) / max(float(filtered["fare_amount"].sum()), 1e-6)
    ) * 100.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Trips", f"{total_trips:,}")
    k2.metric("Total Revenue", f"${total_revenue:,.2f}", delta=f"Avg Tip {tip_pct:.1f}%")
    k3.metric("Avg Fare", f"${avg_fare:,.2f}")
    k4.metric("Avg Trip Distance", f"{avg_distance:.2f} mi")

    st.divider()

    # -------------------------------------------------------------------------
    # Visuals 2 & 3: Revenue by Payment Type (Pie) + Trips by Hour of Day (Line)
    # -------------------------------------------------------------------------
    col1, col2 = st.columns(2)

    with col1:
        pay_df = (
            filtered.groupby("payment_name", as_index=False)["total_amount"]
            .sum()
            .sort_values("total_amount", ascending=False)
        )
        fig_pay = px.pie(
            pay_df,
            names="payment_name",
            values="total_amount",
            title="Revenue by Payment Type",
            hole=0.4,
        )
        fig_pay.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig_pay, use_container_width=True)

    with col2:
        hour_df = (
            filtered.groupby(["pickup_hour", "day_type"], as_index=False)
            .size()
            .rename(columns={"size": "total_trips"})
            .sort_values("pickup_hour")
        )
        fig_hour = px.line(
            hour_df,
            x="pickup_hour",
            y="total_trips",
            color="day_type",
            markers=True,
            title="Trips by Hour of Day (Weekday vs Weekend)",
            labels={"pickup_hour": "Pickup Hour", "total_trips": "Total Trips", "day_type": ""},
        )
        fig_hour.update_xaxes(dtick=2)
        st.plotly_chart(fig_hour, use_container_width=True)

    # -------------------------------------------------------------------------
    # Visuals 4 & 5: Top 10 Pickup Zones (Bar) + Trips by Weekday (Bar)
    # -------------------------------------------------------------------------
    col3, col4 = st.columns(2)

    with col3:
        zone_df = (
            filtered.groupby("pickup_zone", as_index=False)
            .agg(total_trips=("VendorID", "count"), total_revenue=("total_amount", "sum"))
            .sort_values("total_trips", ascending=False)
            .head(10)
            .sort_values("total_trips", ascending=True)
        )
        fig_zone = px.bar(
            zone_df,
            x="total_trips",
            y="pickup_zone",
            orientation="h",
            title="Top 10 Pickup Zones",
            hover_data={"total_revenue": ":$.2f"},
            labels={"total_trips": "Total Trips", "pickup_zone": "Pickup Zone"},
        )
        st.plotly_chart(fig_zone, use_container_width=True)

    with col4:
        weekday_df = (
            filtered.groupby(["pickup_weekday", "pickup_weekday_name"], as_index=False)
            .size()
            .rename(columns={"size": "total_trips"})
            .sort_values("pickup_weekday")
        )
        fig_weekday = px.bar(
            weekday_df,
            x="pickup_weekday_name",
            y="total_trips",
            title="Trips by Weekday",
            category_orders={"pickup_weekday_name": WEEKDAY_ORDER},
            labels={"pickup_weekday_name": "Weekday", "total_trips": "Total Trips"},
        )
        st.plotly_chart(fig_weekday, use_container_width=True)

    # -------------------------------------------------------------------------
    # Visuals 6 & 7: Fare vs Trip Distance (Scatter) + Revenue by Rate Code (Bar)
    # -------------------------------------------------------------------------
    col5, col6 = st.columns(2)

    with col5:
        scatter_df = filtered.head(5000).copy()
        scatter_df["marker_size"] = scatter_df["total_amount"].clip(lower=0.01)
        fig_scatter = px.scatter(
            scatter_df,
            x="trip_distance",
            y="fare_amount",
            color="rate_code_name",
            size="marker_size",
            opacity=0.65,
            title="Fare vs Trip Distance",
            hover_data={"total_amount": ":$.2f", "marker_size": False},
            labels={
                "trip_distance": "Trip Distance (mi)",
                "fare_amount": "Fare Amount ($)",
                "rate_code_name": "Rate Code",
            },
        )
        st.plotly_chart(fig_scatter, use_container_width=True)

    with col6:
        rate_df = (
            filtered.groupby("rate_code_name", as_index=False)["total_amount"]
            .sum()
            .sort_values("total_amount", ascending=False)
        )
        fig_rate = px.bar(
            rate_df,
            x="rate_code_name",
            y="total_amount",
            title="Revenue by Rate Code",
            labels={"rate_code_name": "Rate Code", "total_amount": "Total Revenue ($)"},
        )
        st.plotly_chart(fig_rate, use_container_width=True)

    with st.expander("Preview BigQuery Star-Schema Records (First 20 Rows)"):
        st.dataframe(filtered.head(20), use_container_width=True)


def main() -> None:
    """Run the dashboard behind a clean user-facing error boundary."""
    try:
        _render_dashboard()
    except Exception:
        logger.exception("Unhandled error rendering Uber Analytics Dashboard")
        st.error(
            "Unable to display the dashboard right now. "
            "Please reset your filters or refresh the page."
        )


if __name__ == "__main__":
    main()
