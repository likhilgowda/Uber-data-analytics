"""Unit and integration tests for Uber/NYC TLC transformation, Mage blocks, and GCS ingestion."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict
from unittest.mock import MagicMock

import pandas as pd
import pytest

from mage.data_exporters.export_uber_to_bigquery import export_data_to_big_query
from mage.data_loaders.load_uber_from_gcs import load_data_from_gcs
from mage.transformers.transform_uber_data import transform as mage_transform
from src.ingest.upload_to_gcs import GCSConfig, ingest_raw_data, load_gcs_config
from src.transform.transformer import (
    PAYMENT_TYPE_MAP,
    RATE_CODE_MAP,
    DataQualityError,
    build_payment_type_dim,
    build_rate_code_dim,
    compute_trip_metrics,
    parse_datetimes,
    transform_uber_data,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _make_sample_df(rows: int = 20) -> pd.DataFrame:
    """Create a deterministic valid NYC TLC DataFrame for isolated unit tests."""
    records = []
    for idx in range(rows):
        minute_offset = 10 + (idx % 30)
        records.append(
            {
                "VendorID": 1 + (idx % 2),
                "tpep_pickup_datetime": f"2023-01-{(idx % 28) + 1:02d} {idx % 24:02d}:00:00",
                "tpep_dropoff_datetime": f"2023-01-{(idx % 28) + 1:02d} {idx % 24:02d}:{minute_offset:02d}:00",
                "passenger_count": 1 + (idx % 4),
                "trip_distance": round(1.5 + idx * 0.4, 2),
                "RatecodeID": (idx % 6) + 1,
                "store_and_fwd_flag": "N",
                "PULocationID": 100 + (idx % 5),
                "DOLocationID": 200 + (idx % 5),
                "payment_type": (idx % 6) + 1,
                "fare_amount": round(10.0 + idx * 1.2, 2),
                "extra": 1.0,
                "mta_tax": 0.5,
                "tip_amount": 2.0,
                "tolls_amount": 0.0,
                "improvement_surcharge": 1.0,
                "total_amount": round(14.5 + idx * 1.2, 2),
                "congestion_surcharge": 2.5,
            }
        )
    return pd.DataFrame(records)


def test_parse_datetimes_drops_null_and_invalid_rows() -> None:
    df = _make_sample_df(4)
    df.loc[1, "tpep_pickup_datetime"] = None
    df.loc[2, "tpep_dropoff_datetime"] = "not-a-timestamp"

    cleaned, dropped = parse_datetimes(df)

    assert dropped == 2
    assert len(cleaned) == 2
    assert pd.api.types.is_datetime64_any_dtype(cleaned["tpep_pickup_datetime"])
    assert pd.api.types.is_datetime64_any_dtype(cleaned["tpep_dropoff_datetime"])


def test_rate_code_mapping_covers_all_standard_codes_and_unknown() -> None:
    df = pd.DataFrame({"RatecodeID": [1, 2, 3, 4, 5, 6, 99]})
    rate_dim = build_rate_code_dim(df)

    mapping = dict(zip(rate_dim["RatecodeID"], rate_dim["rate_code_name"]))
    for code, expected_name in RATE_CODE_MAP.items():
        assert mapping[code] == expected_name
    assert mapping[99] == "Unknown"
    assert rate_dim["rate_code_id"].is_unique


def test_payment_type_mapping_covers_all_standard_types_and_unknown() -> None:
    df = pd.DataFrame({"payment_type": [0, 1, 2, 3, 4, 5, 6]})
    pay_dim = build_payment_type_dim(df)

    mapping = dict(zip(pay_dim["payment_type"], pay_dim["payment_name"]))
    for code, expected_name in PAYMENT_TYPE_MAP.items():
        assert mapping[code] == expected_name
    assert mapping[0] == "Unknown"
    assert pay_dim["payment_type_id"].is_unique


def test_trip_duration_and_average_speed_calculation() -> None:
    df = pd.DataFrame(
        {
            "tpep_pickup_datetime": pd.to_datetime(["2023-01-15 10:00:00"]),
            "tpep_dropoff_datetime": pd.to_datetime(["2023-01-15 10:30:00"]),
            "trip_distance": [12.0],
        }
    )
    enriched = compute_trip_metrics(df)

    assert enriched.loc[0, "trip_duration_minutes"] == pytest.approx(30.0)
    assert enriched.loc[0, "average_speed_mph"] == pytest.approx(24.0)


def test_duplicates_and_zero_passengers_are_removed() -> None:
    df = _make_sample_df(25)
    # Append 1 exact duplicate (removed before quality count) and 1 zero-passenger row (1/25 = 4% <= 5%)
    dup_row = df.iloc[[0]].copy()
    df = pd.concat([df, dup_row], ignore_index=True)
    df.loc[5, "passenger_count"] = 0

    tables = transform_uber_data(df)
    fact = tables["fact_table"]
    passenger_dim = tables["passenger_count_dim"]

    assert len(fact) == 24
    assert (passenger_dim["passenger_count"] > 0).all()


def test_data_quality_fails_when_bad_rows_exceed_five_percent() -> None:
    df = _make_sample_df(20)
    # 2 bad rows out of 20 = 10% > 5% threshold
    df.loc[0, "fare_amount"] = -5.0
    df.loc[1, "trip_distance"] = -1.0

    with pytest.raises(DataQualityError, match="exceeding threshold"):
        transform_uber_data(df, max_bad_ratio=0.05)


def test_data_quality_rejects_trips_longer_than_24_hours() -> None:
    df = _make_sample_df(25)
    # Set 1 row duration to 25 hours (1/25 = 4% <= 5%) -> rejected but pipeline succeeds
    df.loc[0, "tpep_pickup_datetime"] = "2023-01-01 00:00:00"
    df.loc[0, "tpep_dropoff_datetime"] = "2023-01-02 01:00:00"

    tables = transform_uber_data(df)
    assert len(tables["fact_table"]) == 24
    assert (tables["fact_table"]["trip_duration_minutes"] <= 1440.0).all()


def test_end_to_end_real_nyc_tlc_sample_and_mage_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_csv = PROJECT_ROOT / "data" / "uber_data.csv"
    zone_csv = PROJECT_ROOT / "data" / "taxi_zone_lookup.csv"
    assert raw_csv.is_file(), "Expected real sample data/uber_data.csv to exist"
    assert zone_csv.is_file(), "Expected data/taxi_zone_lookup.csv to exist"

    monkeypatch.setenv("USE_LOCAL_DATA", "true")
    monkeypatch.setenv("DRY_RUN", "true")

    loaded = load_data_from_gcs()
    tables: Dict[str, pd.DataFrame] = mage_transform(loaded)
    exported = export_data_to_big_query(tables)

    expected_tables = {
        "datetime_dim",
        "passenger_count_dim",
        "trip_distance_dim",
        "rate_code_dim",
        "payment_type_dim",
        "pickup_location_dim",
        "dropoff_location_dim",
        "fact_table",
    }
    assert set(tables.keys()) == expected_tables
    assert set(exported.keys()) == expected_tables

    fact = tables["fact_table"]
    assert len(fact) > 4500
    assert (fact["fare_amount"] > 0).all()
    assert (fact["trip_duration_minutes"] > 0).all()
    assert (fact["trip_duration_minutes"] <= 1440.0).all()

    # Verify foreign-key integrity between fact_table and every dimension
    assert set(fact["datetime_id"]).issubset(set(tables["datetime_dim"]["datetime_id"]))
    assert set(fact["passenger_count_id"]).issubset(
        set(tables["passenger_count_dim"]["passenger_count_id"])
    )
    assert set(fact["trip_distance_id"]).issubset(
        set(tables["trip_distance_dim"]["trip_distance_id"])
    )
    assert set(fact["rate_code_id"]).issubset(
        set(tables["rate_code_dim"]["rate_code_id"])
    )
    assert set(fact["payment_type_id"]).issubset(
        set(tables["payment_type_dim"]["payment_type_id"])
    )
    assert set(fact["pickup_location_id"]).issubset(
        set(tables["pickup_location_dim"]["location_id"])
    )
    assert set(fact["dropoff_location_id"]).issubset(
        set(tables["dropoff_location_dim"]["location_id"])
    )


def test_gcs_ingestion_mock_and_partitioning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cred_file = tmp_path / "sa.json"
    cred_file.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("GCP_PROJECT_ID", "demo-project")
    monkeypatch.setenv("GCS_BUCKET_RAW", "demo-project-uber-raw")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(cred_file))

    config = load_gcs_config()
    assert isinstance(config, GCSConfig)

    sample_csv = tmp_path / "uber_data.csv"
    _make_sample_df(5).to_csv(sample_csv, index=False)

    mock_client = MagicMock()
    mock_bucket = MagicMock()
    mock_blob = MagicMock()
    mock_client.bucket.return_value = mock_bucket
    mock_bucket.blob.return_value = mock_blob

    uris = ingest_raw_data(
        config=config,
        source_path=sample_csv,
        force_partition=True,
        client=mock_client,
    )
    assert uris == ["gs://demo-project-uber-raw/raw/year=2023/month=01/uber_data.csv"]
    mock_blob.upload_from_string.assert_called_once()


def test_looker_studio_spec_json_is_valid() -> None:
    spec_path = PROJECT_ROOT / "dashboards" / "looker_studio" / "dashboard_spec.json"
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert len(spec["visuals"]) == 7
    assert len(spec["filters"]) == 3


def test_streamlit_date_range_normalization() -> None:
    from datetime import date

    from dashboards.streamlit_app import _normalize_date_range

    min_d = date(2023, 1, 1)
    max_d = date(2023, 1, 31)

    assert _normalize_date_range((date(2023, 1, 5), date(2023, 1, 10)), min_d, max_d) == (
        date(2023, 1, 5),
        date(2023, 1, 10),
    )
    assert _normalize_date_range((date(2023, 1, 5),), min_d, max_d) == (
        date(2023, 1, 5),
        date(2023, 1, 5),
    )
    assert _normalize_date_range((), min_d, max_d) == (min_d, max_d)
    assert _normalize_date_range(date(2023, 1, 8), min_d, max_d) == (
        date(2023, 1, 8),
        date(2023, 1, 8),
    )
    assert _normalize_date_range(None, min_d, max_d) == (min_d, max_d)
