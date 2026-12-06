"""Star-schema transformation and data quality validation for NYC TLC taxi/Uber trips.

Transforms raw NYC TLC Yellow Taxi trip CSV records into a normalized BigQuery-ready
star schema consisting of 7 dimension tables and 1 partitioned/clustered fact table.
"""

from __future__ import annotations

import logging
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger("transform.transformer")

RATE_CODE_MAP: Dict[int, str] = {
    1: "Standard",
    2: "JFK",
    3: "Newark",
    4: "Nassau/Westchester",
    5: "Negotiated",
    6: "Group ride",
}

PAYMENT_TYPE_MAP: Dict[int, str] = {
    1: "Credit card",
    2: "Cash",
    3: "No charge",
    4: "Dispute",
    5: "Unknown",
    6: "Voided",
}

MAX_TRIP_DURATION_MINUTES: float = 24.0 * 60.0
DEFAULT_MAX_BAD_RATIO: float = 0.05

REQUIRED_RAW_COLUMNS = {
    "VendorID",
    "tpep_pickup_datetime",
    "tpep_dropoff_datetime",
    "passenger_count",
    "trip_distance",
    "RatecodeID",
    "store_and_fwd_flag",
    "PULocationID",
    "DOLocationID",
    "payment_type",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "total_amount",
    "congestion_surcharge",
}


class DataQualityError(ValueError):
    """Raised when rejected rows exceed the allowed data quality threshold."""


def parse_datetimes(df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """Parse pickup and dropoff timestamps and drop rows with null datetimes.

    Args:
        df: Raw trip DataFrame.

    Returns:
        Tuple of (cleaned DataFrame with parsed datetimes, count of dropped rows).
    """
    result = df.copy()
    result["tpep_pickup_datetime"] = pd.to_datetime(
        result["tpep_pickup_datetime"], errors="coerce"
    )
    result["tpep_dropoff_datetime"] = pd.to_datetime(
        result["tpep_dropoff_datetime"], errors="coerce"
    )

    null_mask = (
        result["tpep_pickup_datetime"].isna() | result["tpep_dropoff_datetime"].isna()
    )
    dropped_count = int(null_mask.sum())
    if dropped_count > 0:
        logger.warning(
            "Dropped %d row(s) due to null or unparseable pickup/dropoff datetimes.",
            dropped_count,
        )
    return result.loc[~null_mask].reset_index(drop=True), dropped_count


def compute_trip_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Compute `trip_duration_minutes` and `average_speed_mph`.

    Assumes `tpep_pickup_datetime` and `tpep_dropoff_datetime` are already parsed.
    """
    result = df.copy()
    duration_seconds = (
        result["tpep_dropoff_datetime"] - result["tpep_pickup_datetime"]
    ).dt.total_seconds()
    result["trip_duration_minutes"] = (duration_seconds / 60.0).round(2)

    duration_hours = duration_seconds / 3600.0
    valid_duration = duration_hours > 0
    result["average_speed_mph"] = np.where(
        valid_duration,
        (result["trip_distance"] / duration_hours).round(2),
        0.0,
    )
    return result


def validate_and_filter_rows(
    df: pd.DataFrame,
    null_datetime_count: int = 0,
    max_bad_ratio: float = DEFAULT_MAX_BAD_RATIO,
) -> pd.DataFrame:
    """Apply business data quality checks, log rejected rows, and enforce threshold.

    Rules enforced:
        - `passenger_count > 0`
        - `fare_amount > 0`
        - `trip_distance >= 0`
        - `0 < trip_duration_minutes <= 1440` (between 0 and 24 hours)

    Raises:
        DataQualityError: If `(total_bad_rows / total_input_rows) > max_bad_ratio`.
    """
    total_rows = len(df) + null_datetime_count
    if total_rows == 0:
        raise DataQualityError("Input dataset contains 0 rows after parsing.")

    passenger_numeric = pd.to_numeric(df["passenger_count"], errors="coerce").fillna(0)
    fare_numeric = pd.to_numeric(df["fare_amount"], errors="coerce").fillna(-1)
    distance_numeric = pd.to_numeric(df["trip_distance"], errors="coerce").fillna(-1)
    duration_numeric = pd.to_numeric(
        df["trip_duration_minutes"], errors="coerce"
    ).fillna(-1)

    bad_passenger = passenger_numeric <= 0
    bad_fare = fare_numeric <= 0
    bad_distance = distance_numeric < 0
    bad_duration = (duration_numeric <= 0) | (
        duration_numeric > MAX_TRIP_DURATION_MINUTES
    )

    bad_mask = bad_passenger | bad_fare | bad_distance | bad_duration
    rejected_df = df.loc[bad_mask]

    if not rejected_df.empty:
        logger.warning(
            "Rejected %d row(s) during quality checks | zero/null passenger=%d, "
            "fare<=0=%d, distance<0=%d, duration_out_of_range=%d",
            len(rejected_df),
            int(bad_passenger.sum()),
            int(bad_fare.sum()),
            int(bad_distance.sum()),
            int(bad_duration.sum()),
        )
        sample_cols = [
            col
            for col in [
                "VendorID",
                "tpep_pickup_datetime",
                "passenger_count",
                "trip_distance",
                "fare_amount",
                "trip_duration_minutes",
            ]
            if col in rejected_df.columns
        ]
        logger.debug(
            "Sample rejected rows (up to 5):\n%s",
            rejected_df[sample_cols].head(5).to_string(index=False),
        )

    total_bad = null_datetime_count + int(bad_mask.sum())
    bad_ratio = total_bad / total_rows
    logger.info(
        "Data quality summary: total=%d, valid=%d, bad=%d (%.2f%%), threshold=%.2f%%",
        total_rows,
        total_rows - total_bad,
        total_bad,
        bad_ratio * 100.0,
        max_bad_ratio * 100.0,
    )

    if bad_ratio > max_bad_ratio:
        raise DataQualityError(
            f"Data quality check failed: {total_bad}/{total_rows} rows "
            f"({bad_ratio:.2%}) failed validation, exceeding threshold of {max_bad_ratio:.2%}."
        )

    return df.loc[~bad_mask].reset_index(drop=True)


def build_datetime_dim(df: pd.DataFrame) -> pd.DataFrame:
    """Create `datetime_dim` with pickup/dropoff calendar attributes and `datetime_id`."""
    datetime_dim = (
        df[["tpep_pickup_datetime", "tpep_dropoff_datetime"]]
        .drop_duplicates()
        .sort_values(["tpep_pickup_datetime", "tpep_dropoff_datetime"])
        .reset_index(drop=True)
    )
    datetime_dim["datetime_id"] = np.arange(1, len(datetime_dim) + 1, dtype="int64")

    pickup = datetime_dim["tpep_pickup_datetime"]
    dropoff = datetime_dim["tpep_dropoff_datetime"]

    datetime_dim["pickup_date"] = pickup.dt.date
    datetime_dim["pickup_hour"] = pickup.dt.hour.astype("int64")
    datetime_dim["pickup_day"] = pickup.dt.day.astype("int64")
    datetime_dim["pickup_month"] = pickup.dt.month.astype("int64")
    datetime_dim["pickup_year"] = pickup.dt.year.astype("int64")
    datetime_dim["pickup_weekday"] = pickup.dt.weekday.astype("int64")
    datetime_dim["pickup_weekday_name"] = pickup.dt.day_name()

    datetime_dim["dropoff_hour"] = dropoff.dt.hour.astype("int64")
    datetime_dim["dropoff_day"] = dropoff.dt.day.astype("int64")
    datetime_dim["dropoff_month"] = dropoff.dt.month.astype("int64")
    datetime_dim["dropoff_year"] = dropoff.dt.year.astype("int64")
    datetime_dim["dropoff_weekday"] = dropoff.dt.weekday.astype("int64")

    ordered_cols = [
        "datetime_id",
        "tpep_pickup_datetime",
        "tpep_dropoff_datetime",
        "pickup_date",
        "pickup_hour",
        "pickup_day",
        "pickup_month",
        "pickup_year",
        "pickup_weekday",
        "pickup_weekday_name",
        "dropoff_hour",
        "dropoff_day",
        "dropoff_month",
        "dropoff_year",
        "dropoff_weekday",
    ]
    return datetime_dim[ordered_cols]


def build_passenger_count_dim(df: pd.DataFrame) -> pd.DataFrame:
    """Create `passenger_count_dim` with unique `passenger_count_id`."""
    dim = (
        df[["passenger_count"]]
        .drop_duplicates()
        .sort_values("passenger_count")
        .reset_index(drop=True)
    )
    dim["passenger_count"] = dim["passenger_count"].astype("int64")
    dim["passenger_count_id"] = np.arange(1, len(dim) + 1, dtype="int64")
    return dim[["passenger_count_id", "passenger_count"]]


def build_trip_distance_dim(df: pd.DataFrame) -> pd.DataFrame:
    """Create `trip_distance_dim` with unique `trip_distance_id`."""
    dim = (
        df[["trip_distance"]]
        .drop_duplicates()
        .sort_values("trip_distance")
        .reset_index(drop=True)
    )
    dim["trip_distance"] = dim["trip_distance"].astype("float64")
    dim["trip_distance_id"] = np.arange(1, len(dim) + 1, dtype="int64")
    return dim[["trip_distance_id", "trip_distance"]]


def build_rate_code_dim(df: pd.DataFrame) -> pd.DataFrame:
    """Create `rate_code_dim` mapping `RatecodeID` to human-readable `rate_code_name`."""
    dim = (
        df[["RatecodeID"]]
        .drop_duplicates()
        .sort_values("RatecodeID")
        .reset_index(drop=True)
    )
    dim["RatecodeID"] = dim["RatecodeID"].astype("int64")
    dim["rate_code_name"] = dim["RatecodeID"].map(RATE_CODE_MAP).fillna("Unknown")
    dim["rate_code_id"] = np.arange(1, len(dim) + 1, dtype="int64")
    return dim[["rate_code_id", "RatecodeID", "rate_code_name"]]


def build_payment_type_dim(df: pd.DataFrame) -> pd.DataFrame:
    """Create `payment_type_dim` mapping `payment_type` to `payment_name`."""
    dim = (
        df[["payment_type"]]
        .drop_duplicates()
        .sort_values("payment_type")
        .reset_index(drop=True)
    )
    dim["payment_type"] = dim["payment_type"].astype("int64")
    dim["payment_name"] = dim["payment_type"].map(PAYMENT_TYPE_MAP).fillna("Unknown")
    dim["payment_type_id"] = np.arange(1, len(dim) + 1, dtype="int64")
    return dim[["payment_type_id", "payment_type", "payment_name"]]


def build_location_dim(
    location_ids: pd.Series,
    zone_lookup_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Create a location dimension (`pickup_location_dim` or `dropoff_location_dim`).

    Enriches NYC TLC `LocationID` values with `Borough`, `Zone`, and `service_zone`
    from `taxi_zone_lookup.csv`, filling any missing IDs with `"Unknown"` so
    foreign-key joins in `fact_table` never drop records.
    """
    observed_ids = pd.DataFrame(
        {"LocationID": pd.Series(location_ids.unique(), dtype="int64")}
    )

    if zone_lookup_df is not None and not zone_lookup_df.empty:
        lookup = zone_lookup_df[
            ["LocationID", "Borough", "Zone", "service_zone"]
        ].copy()
        lookup["LocationID"] = pd.to_numeric(
            lookup["LocationID"], errors="coerce"
        ).astype("int64")
        dim = pd.merge(lookup, observed_ids, on="LocationID", how="outer")
    else:
        dim = observed_ids.copy()
        dim["Borough"] = "Unknown"
        dim["Zone"] = "Unknown"
        dim["service_zone"] = "Unknown"

    dim["Borough"] = dim["Borough"].fillna("Unknown").astype(str)
    dim["Zone"] = dim["Zone"].fillna("Unknown").astype(str)
    dim["service_zone"] = dim["service_zone"].fillna("Unknown").astype(str)
    dim = dim.drop_duplicates(subset=["LocationID"]).sort_values("LocationID").reset_index(drop=True)
    dim["location_id"] = dim["LocationID"].astype("int64")
    return dim[["location_id", "LocationID", "Borough", "Zone", "service_zone"]]


def transform_uber_data(
    raw_df: pd.DataFrame,
    zone_lookup_df: Optional[pd.DataFrame] = None,
    max_bad_ratio: float = DEFAULT_MAX_BAD_RATIO,
) -> Dict[str, pd.DataFrame]:
    """Run the full cleaning, quality validation, and star-schema transformation.

    Args:
        raw_df: Raw NYC TLC Yellow Taxi / Uber trip DataFrame.
        zone_lookup_df: Optional NYC TLC taxi zone lookup DataFrame.
        max_bad_ratio: Maximum allowable proportion of rejected rows (default 5%).

    Returns:
        Dictionary containing:
            - `datetime_dim`
            - `passenger_count_dim`
            - `trip_distance_dim`
            - `rate_code_dim`
            - `payment_type_dim`
            - `pickup_location_dim`
            - `dropoff_location_dim`
            - `fact_table`
    """
    missing_cols = REQUIRED_RAW_COLUMNS - set(raw_df.columns)
    if missing_cols:
        raise ValueError(f"Missing required input columns: {sorted(missing_cols)}")

    logger.info("Starting transformation on %d raw rows.", len(raw_df))

    # 1. Parse datetimes and drop rows with null pickup/dropoff timestamps
    df, null_dt_count = parse_datetimes(raw_df)

    # 2. Deduplicate identical trip records
    before_dedup = len(df)
    df = df.drop_duplicates().reset_index(drop=True)
    duplicates_removed = before_dedup - len(df)
    if duplicates_removed > 0:
        logger.info("Removed %d duplicate row(s).", duplicates_removed)

    # 3. Compute trip duration and average speed
    df = compute_trip_metrics(df)

    # 4. Enforce data quality checks (including zero passenger removal) & threshold
    df = validate_and_filter_rows(
        df, null_datetime_count=null_dt_count, max_bad_ratio=max_bad_ratio
    )

    # Normalize key integer/string columns prior to building dimensions
    df["VendorID"] = pd.to_numeric(df["VendorID"], errors="coerce").fillna(0).astype("int64")
    df["passenger_count"] = df["passenger_count"].astype("int64")
    df["trip_distance"] = df["trip_distance"].astype("float64")
    df["RatecodeID"] = (
        pd.to_numeric(df["RatecodeID"], errors="coerce").fillna(99).astype("int64")
    )
    df["payment_type"] = (
        pd.to_numeric(df["payment_type"], errors="coerce").fillna(5).astype("int64")
    )
    df["PULocationID"] = (
        pd.to_numeric(df["PULocationID"], errors="coerce").fillna(0).astype("int64")
    )
    df["DOLocationID"] = (
        pd.to_numeric(df["DOLocationID"], errors="coerce").fillna(0).astype("int64")
    )
    df["store_and_fwd_flag"] = (
        df["store_and_fwd_flag"].fillna("N").astype(str).str.strip()
    )

    numeric_fee_cols = [
        "fare_amount",
        "extra",
        "mta_tax",
        "tip_amount",
        "tolls_amount",
        "improvement_surcharge",
        "total_amount",
        "congestion_surcharge",
    ]
    for col in numeric_fee_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype("float64")

    # 5. Build dimension tables
    datetime_dim = build_datetime_dim(df)
    passenger_count_dim = build_passenger_count_dim(df)
    trip_distance_dim = build_trip_distance_dim(df)
    rate_code_dim = build_rate_code_dim(df)
    payment_type_dim = build_payment_type_dim(df)
    pickup_location_dim = build_location_dim(df["PULocationID"], zone_lookup_df)
    dropoff_location_dim = build_location_dim(df["DOLocationID"], zone_lookup_df)

    # 6. Assemble fact_table via deterministic foreign-key joins
    fact = df.merge(
        datetime_dim[["datetime_id", "tpep_pickup_datetime", "tpep_dropoff_datetime", "pickup_date"]],
        on=["tpep_pickup_datetime", "tpep_dropoff_datetime"],
        how="left",
    )
    fact = fact.merge(passenger_count_dim, on="passenger_count", how="left")
    fact = fact.merge(trip_distance_dim, on="trip_distance", how="left")
    fact = fact.merge(
        rate_code_dim[["rate_code_id", "RatecodeID"]], on="RatecodeID", how="left"
    )
    fact = fact.merge(
        payment_type_dim[["payment_type_id", "payment_type"]],
        on="payment_type",
        how="left",
    )
    fact = fact.merge(
        pickup_location_dim[["location_id", "LocationID"]].rename(
            columns={"location_id": "pickup_location_id"}
        ),
        left_on="PULocationID",
        right_on="LocationID",
        how="left",
    ).drop(columns=["LocationID"])
    fact = fact.merge(
        dropoff_location_dim[["location_id", "LocationID"]].rename(
            columns={"location_id": "dropoff_location_id"}
        ),
        left_on="DOLocationID",
        right_on="LocationID",
        how="left",
    ).drop(columns=["LocationID"])

    fact_columns = [
        "VendorID",
        "datetime_id",
        "passenger_count_id",
        "trip_distance_id",
        "rate_code_id",
        "store_and_fwd_flag",
        "pickup_location_id",
        "dropoff_location_id",
        "payment_type_id",
        "pickup_date",
        "fare_amount",
        "extra",
        "mta_tax",
        "tip_amount",
        "tolls_amount",
        "improvement_surcharge",
        "total_amount",
        "congestion_surcharge",
        "trip_duration_minutes",
        "average_speed_mph",
    ]
    fact_table = fact[fact_columns].reset_index(drop=True)

    logger.info(
        "Transformation complete | fact_table rows=%d, datetime_dim=%d, "
        "pickup_location_dim=%d, dropoff_location_dim=%d",
        len(fact_table),
        len(datetime_dim),
        len(pickup_location_dim),
        len(dropoff_location_dim),
    )

    return {
        "datetime_dim": datetime_dim,
        "passenger_count_dim": passenger_count_dim,
        "trip_distance_dim": trip_distance_dim,
        "rate_code_dim": rate_code_dim,
        "payment_type_dim": payment_type_dim,
        "pickup_location_dim": pickup_location_dim,
        "dropoff_location_dim": dropoff_location_dim,
        "fact_table": fact_table,
    }
