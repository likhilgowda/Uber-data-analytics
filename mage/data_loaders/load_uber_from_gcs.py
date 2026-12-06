"""Mage data loader block: Load raw NYC TLC Uber/Taxi CSV from GCS."""

from __future__ import annotations

import io
import logging
import os
from pathlib import Path
from typing import Any, Dict

import pandas as pd
from dotenv import load_dotenv

if "data_loader" not in globals():
    try:
        from mage_ai.data_preparation.decorators import data_loader
    except ImportError:
        def data_loader(func: Any) -> Any:
            return func

if "test" not in globals():
    try:
        from mage_ai.data_preparation.decorators import test
    except ImportError:
        def test(func: Any) -> Any:
            return func

logger = logging.getLogger("mage.load_uber_from_gcs")


def _download_blob_as_df(bucket: Any, blob_name: str) -> pd.DataFrame:
    """Download a CSV blob from a GCS bucket into a Pandas DataFrame."""
    blob = bucket.blob(blob_name)
    if not blob.exists():
        raise FileNotFoundError(
            f"GCS object not found: gs://{bucket.name}/{blob_name}"
        )
    content = blob.download_as_bytes()
    return pd.read_csv(io.BytesIO(content))


def _resolve_project_root() -> Path:
    """Resolve repository root whether executed via Mage (`exec`) or direct Python."""
    if "__file__" in globals():
        return Path(__file__).resolve().parents[2]
    candidates = [Path.cwd(), Path.cwd().parent]
    try:
        from mage_ai.settings.repo import get_repo_path

        repo = Path(get_repo_path())
        candidates.extend([repo, repo.parent])
    except Exception:
        pass
    for candidate in candidates:
        if (candidate / "data" / "uber_data.csv").is_file() or (
            candidate / "src" / "transform"
        ).is_dir():
            return candidate
    return Path.cwd()


@data_loader
def load_data_from_gcs(*args: Any, **kwargs: Any) -> Dict[str, pd.DataFrame]:
    """Load `uber_data.csv` and `taxi_zone_lookup.csv` from GCS (or local fallback).

    Reads `GCP_PROJECT_ID`, `GCS_BUCKET_RAW`, and `GOOGLE_APPLICATION_CREDENTIALS`
    from the environment. Set `USE_LOCAL_DATA=true` to test locally without GCS.
    """
    project_root = _resolve_project_root()
    env_path = project_root / ".env"
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path)
    else:
        load_dotenv()
    use_local = os.getenv("USE_LOCAL_DATA", "false").lower() == "true"

    if use_local:
        raw_path = project_root / os.getenv("LOCAL_RAW_DATA_PATH", "data/uber_data.csv")
        zone_path = project_root / os.getenv(
            "LOCAL_ZONE_LOOKUP_PATH", "data/taxi_zone_lookup.csv"
        )
        logger.info("USE_LOCAL_DATA=true -> reading local CSVs from %s", raw_path)
        trips_df = pd.read_csv(raw_path)
        zones_df = pd.read_csv(zone_path) if zone_path.is_file() else pd.DataFrame()
        return {"trips": trips_df, "zones": zones_df}

    from google.cloud import storage

    project_id = os.getenv("GCP_PROJECT_ID", "").strip()
    bucket_name = os.getenv("GCS_BUCKET_RAW", "").strip()
    if not project_id or not bucket_name:
        raise EnvironmentError(
            "GCP_PROJECT_ID and GCS_BUCKET_RAW must be set in environment variables."
        )

    client = storage.Client(project=project_id)
    bucket = client.bucket(bucket_name)

    blob_name = kwargs.get("source_blob", "uber_data.csv")
    logger.info("Loading gs://%s/%s", bucket_name, blob_name)
    trips_df = _download_blob_as_df(bucket, blob_name)

    zone_blob = kwargs.get("zone_blob", "reference/taxi_zone_lookup.csv")
    try:
        zones_df = _download_blob_as_df(bucket, zone_blob)
    except FileNotFoundError:
        local_zone_path = project_root / "data/taxi_zone_lookup.csv"
        if local_zone_path.is_file():
            logger.warning(
                "Zone lookup blob gs://%s/%s not found; using local %s",
                bucket_name,
                zone_blob,
                local_zone_path,
            )
            zones_df = pd.read_csv(local_zone_path)
        else:
            logger.warning("Zone lookup not found in GCS or locally; using Unknown.")
            zones_df = pd.DataFrame()

    logger.info("Loaded %d raw trip rows and %d zone rows.", len(trips_df), len(zones_df))
    return {"trips": trips_df, "zones": zones_df}


@test
def test_output(output: Dict[str, pd.DataFrame], *args: Any) -> None:
    """Validate that loaded data is non-empty and contains expected keys."""
    assert output is not None, "Loader output is None"
    assert "trips" in output, "Missing 'trips' DataFrame in loader output"
    assert len(output["trips"]) > 0, "Loaded trips DataFrame is empty"
