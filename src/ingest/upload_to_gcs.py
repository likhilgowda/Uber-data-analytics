"""Upload raw NYC TLC Uber/Yellow Taxi CSV data to Google Cloud Storage.

Supports direct single-file upload (`gs://<bucket>/uber_data.csv`) as well as
automatic year/month partitioning (`gs://<bucket>/raw/year=YYYY/month=MM/uber_data.csv`)
when the input CSV exceeds the configured size threshold.

Required environment variables:
    GCP_PROJECT_ID: Target Google Cloud project ID.
    GCS_BUCKET_RAW: Destination GCS bucket name (e.g. `<project>-uber-raw`).
    GOOGLE_APPLICATION_CREDENTIALS: Path to the GCP service account JSON key.
"""

from __future__ import annotations

import argparse
import io
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional

import pandas as pd
from dotenv import load_dotenv

if TYPE_CHECKING:
    from google.cloud import storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("ingest.upload_to_gcs")

DEFAULT_RAW_FILE = "data/uber_data.csv"
DEFAULT_ZONE_FILE = "data/taxi_zone_lookup.csv"
DEFAULT_PARTITION_THRESHOLD_MB = 100.0


@dataclass(frozen=True)
class GCSConfig:
    """Configuration loaded from environment variables for GCS ingestion."""

    project_id: str
    bucket_raw: str
    credentials_path: str
    partition_threshold_mb: float = DEFAULT_PARTITION_THRESHOLD_MB


def load_gcs_config(env_file: Optional[str] = None) -> GCSConfig:
    """Load and validate GCS configuration from environment variables.

    Args:
        env_file: Optional path to a `.env` file to load before reading env vars.

    Returns:
        Validated `GCSConfig` instance.

    Raises:
        EnvironmentError: If required environment variables are missing or invalid.
        FileNotFoundError: If `GOOGLE_APPLICATION_CREDENTIALS` points to a missing file.
    """
    if env_file:
        load_dotenv(dotenv_path=env_file)
    else:
        load_dotenv()

    project_id = os.getenv("GCP_PROJECT_ID", "").strip()
    bucket_raw = os.getenv("GCS_BUCKET_RAW", "").strip()
    credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()

    missing = [
        name
        for name, val in [
            ("GCP_PROJECT_ID", project_id),
            ("GCS_BUCKET_RAW", bucket_raw),
        ]
        if not val
    ]
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}. "
            "Set them in your shell or .env file (see .env.example)."
        )

    if credentials_path and not Path(credentials_path).is_file():
        raise FileNotFoundError(
            f"GOOGLE_APPLICATION_CREDENTIALS file not found: {credentials_path}"
        )
    if not credentials_path:
        logger.info(
            "GOOGLE_APPLICATION_CREDENTIALS not set; using Application Default Credentials (ADC)."
        )

    threshold_raw = os.getenv(
        "GCS_PARTITION_THRESHOLD_MB", str(DEFAULT_PARTITION_THRESHOLD_MB)
    )
    try:
        threshold_mb = float(threshold_raw)
    except ValueError as exc:
        raise EnvironmentError(
            f"Invalid GCS_PARTITION_THRESHOLD_MB value: {threshold_raw}"
        ) from exc

    return GCSConfig(
        project_id=project_id,
        bucket_raw=bucket_raw,
        credentials_path=credentials_path,
        partition_threshold_mb=threshold_mb,
    )


def get_storage_client(project_id: str) -> "storage.Client":
    """Create an authenticated Google Cloud Storage client."""
    from google.cloud import storage

    return storage.Client(project=project_id)


def upload_file_to_blob(
    client: storage.Client,
    bucket_name: str,
    source_path: Path,
    destination_blob_name: str,
    content_type: str = "text/csv",
) -> str:
    """Upload a local file to a GCS blob and return its `gs://` URI."""
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(destination_blob_name)
    logger.info(
        "Uploading %s (%.2f MB) -> gs://%s/%s",
        source_path,
        source_path.stat().st_size / (1024 * 1024),
        bucket_name,
        destination_blob_name,
    )
    blob.upload_from_filename(str(source_path), content_type=content_type)
    uri = f"gs://{bucket_name}/{destination_blob_name}"
    logger.info("Upload complete: %s", uri)
    return uri


def upload_partitioned_csv(
    client: storage.Client,
    bucket_name: str,
    source_path: Path,
    prefix: str = "raw",
    chunk_size: int = 100_000,
) -> List[str]:
    """Partition a large CSV by pickup year/month and upload each partition to GCS.

    Reads the CSV in chunks to keep memory usage bounded and writes each
    `(year, month)` slice to `gs://<bucket>/<prefix>/year=YYYY/month=MM/uber_data.csv`.
    """
    logger.info(
        "Partitioning %s by year/month into gs://%s/%s/",
        source_path,
        bucket_name,
        prefix,
    )
    bucket = client.bucket(bucket_name)
    partition_buffers: Dict[str, List[pd.DataFrame]] = {}

    for chunk_idx, chunk in enumerate(
        pd.read_csv(source_path, chunksize=chunk_size), start=1
    ):
        pickup_dt = pd.to_datetime(chunk["tpep_pickup_datetime"], errors="coerce")
        valid_mask = pickup_dt.notna()
        if not valid_mask.all():
            dropped = int((~valid_mask).sum())
            logger.warning(
                "Chunk %d: skipping %d rows with invalid tpep_pickup_datetime during partitioning.",
                chunk_idx,
                dropped,
            )
            chunk = chunk.loc[valid_mask].copy()
            pickup_dt = pickup_dt.loc[valid_mask]

        chunk["_year"] = pickup_dt.dt.year
        chunk["_month"] = pickup_dt.dt.month

        for (year, month), group in chunk.groupby(["_year", "_month"], sort=True):
            key = f"{int(year):04d}/{int(month):02d}"
            clean_group = group.drop(columns=["_year", "_month"])
            partition_buffers.setdefault(key, []).append(clean_group)

    uploaded_uris: List[str] = []
    for key, frames in sorted(partition_buffers.items()):
        year_str, month_str = key.split("/")
        partition_df = pd.concat(frames, ignore_index=True)
        blob_name = f"{prefix}/year={year_str}/month={month_str}/uber_data.csv"
        csv_buffer = io.StringIO()
        partition_df.to_csv(csv_buffer, index=False)

        blob = bucket.blob(blob_name)
        blob.upload_from_string(csv_buffer.getvalue(), content_type="text/csv")
        uri = f"gs://{bucket_name}/{blob_name}"
        logger.info(
            "Uploaded partition (%d rows) -> %s", len(partition_df), uri
        )
        uploaded_uris.append(uri)

    return uploaded_uris


def ingest_raw_data(
    config: GCSConfig,
    source_path: Path,
    zone_lookup_path: Optional[Path] = None,
    destination_blob: str = "uber_data.csv",
    force_partition: bool = False,
    client: Optional[storage.Client] = None,
) -> List[str]:
    """Ingest raw trip CSV (and optional zone lookup CSV) into GCS.

    Always uploads the canonical `uber_data.csv` object when below the partition
    threshold, and partitions by year/month when file size >= threshold or
    `force_partition=True`.
    """
    if not source_path.is_file():
        raise FileNotFoundError(f"Raw data file not found: {source_path}")

    gcs_client = client or get_storage_client(config.project_id)
    file_size_mb = source_path.stat().st_size / (1024 * 1024)
    uploaded: List[str] = []

    if force_partition or file_size_mb >= config.partition_threshold_mb:
        logger.info(
            "File size %.2f MB >= threshold %.2f MB (or force_partition=%s); uploading year/month partitions.",
            file_size_mb,
            config.partition_threshold_mb,
            force_partition,
        )
        uploaded.extend(
            upload_partitioned_csv(
                client=gcs_client,
                bucket_name=config.bucket_raw,
                source_path=source_path,
            )
        )
    else:
        uploaded.append(
            upload_file_to_blob(
                client=gcs_client,
                bucket_name=config.bucket_raw,
                source_path=source_path,
                destination_blob_name=destination_blob,
            )
        )

    if zone_lookup_path and zone_lookup_path.is_file():
        uploaded.append(
            upload_file_to_blob(
                client=gcs_client,
                bucket_name=config.bucket_raw,
                source_path=zone_lookup_path,
                destination_blob_name="reference/taxi_zone_lookup.csv",
            )
        )

    return uploaded


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments for the GCS ingestion script."""
    parser = argparse.ArgumentParser(
        description="Upload raw NYC TLC Uber/Yellow Taxi CSV data to GCS."
    )
    parser.add_argument(
        "--source",
        default=os.getenv("LOCAL_RAW_DATA_PATH", DEFAULT_RAW_FILE),
        help=f"Path to raw CSV file (default: {DEFAULT_RAW_FILE}).",
    )
    parser.add_argument(
        "--zone-lookup",
        default=os.getenv("LOCAL_ZONE_LOOKUP_PATH", DEFAULT_ZONE_FILE),
        help=f"Optional path to taxi_zone_lookup.csv (default: {DEFAULT_ZONE_FILE}).",
    )
    parser.add_argument(
        "--destination-blob",
        default="uber_data.csv",
        help="Destination blob name in GCS when unpartitioned (default: uber_data.csv).",
    )
    parser.add_argument(
        "--force-partition",
        action="store_true",
        help="Partition data by year/month in GCS regardless of file size.",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="Optional path to .env file.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for uploading raw data to GCS."""
    args = parse_args(argv)
    try:
        config = load_gcs_config(env_file=args.env_file)
        uris = ingest_raw_data(
            config=config,
            source_path=Path(args.source),
            zone_lookup_path=Path(args.zone_lookup) if args.zone_lookup else None,
            destination_blob=args.destination_blob,
            force_partition=args.force_partition,
        )
        logger.info("Successfully uploaded %d object(s): %s", len(uris), uris)
        return 0
    except Exception as exc:
        logger.error("GCS ingestion failed: %s", exc, exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
