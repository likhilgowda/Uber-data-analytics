"""Mage data exporter block: Export star-schema tables to Google BigQuery."""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List

import pandas as pd
from dotenv import load_dotenv

if "data_exporter" not in globals():
    try:
        from mage_ai.data_preparation.decorators import data_exporter
    except ImportError:
        def data_exporter(func: Any) -> Any:
            return func

logger = logging.getLogger("mage.export_uber_to_bigquery")

TABLE_LOAD_ORDER: List[str] = [
    "datetime_dim",
    "passenger_count_dim",
    "trip_distance_dim",
    "rate_code_dim",
    "payment_type_dim",
    "pickup_location_dim",
    "dropoff_location_dim",
    "fact_table",
]


@data_exporter
def export_data_to_big_query(
    data: Dict[str, pd.DataFrame], *args: Any, **kwargs: Any
) -> Dict[str, int]:
    """Load dimension and fact tables into the BigQuery `uber_analytics` dataset.

    Partitioning (`pickup_date`) and clustering (`pickup_location_id`) are applied
    on `fact_table`. Set `DRY_RUN=true` to validate without calling BigQuery.
    """
    load_dotenv()

    if os.getenv("DRY_RUN", "false").lower() == "true":
        row_counts = {name: len(data[name]) for name in TABLE_LOAD_ORDER if name in data}
        logger.info("DRY_RUN=true -> skipping BigQuery export. Row counts: %s", row_counts)
        return row_counts

    from google.cloud import bigquery

    project_id = os.getenv("GCP_PROJECT_ID", "").strip()
    dataset_id = os.getenv("BIGQUERY_DATASET", "uber_analytics").strip()
    location = os.getenv("BIGQUERY_LOCATION", "US").strip()
    write_disp_name = os.getenv("BQ_WRITE_DISPOSITION", "WRITE_TRUNCATE").strip().upper()

    if not project_id:
        raise EnvironmentError("GCP_PROJECT_ID must be set to export to BigQuery.")

    write_disposition = getattr(
        bigquery.WriteDisposition,
        write_disp_name,
        bigquery.WriteDisposition.WRITE_TRUNCATE,
    )

    client = bigquery.Client(project=project_id, location=location)
    dataset_ref = bigquery.Dataset(f"{project_id}.{dataset_id}")
    dataset_ref.location = location
    client.create_dataset(dataset_ref, exists_ok=True)

    exported_counts: Dict[str, int] = {}

    for table_name in TABLE_LOAD_ORDER:
        if table_name not in data:
            logger.warning("Skipping missing table '%s' in transformer output.", table_name)
            continue

        df = data[table_name].copy()
        table_id = f"{project_id}.{dataset_id}.{table_name}"

        job_config_kwargs: Dict[str, Any] = {
            "write_disposition": write_disposition,
        }

        if table_name == "fact_table":
            df["pickup_date"] = pd.to_datetime(df["pickup_date"]).dt.date
            enable_partitioning = (
                os.getenv("BQ_ENABLE_PARTITIONING", "auto").strip().lower()
            )
            if enable_partitioning != "false":
                job_config_kwargs["time_partitioning"] = bigquery.TimePartitioning(
                    type_=bigquery.TimePartitioningType.DAY,
                    field="pickup_date",
                )
            job_config_kwargs["clustering_fields"] = ["pickup_location_id"]
            job_config_kwargs["schema"] = [
                bigquery.SchemaField("pickup_date", "DATE"),
            ]
        elif table_name == "datetime_dim":
            df["pickup_date"] = pd.to_datetime(df["pickup_date"]).dt.date
            job_config_kwargs["schema"] = [
                bigquery.SchemaField("tpep_pickup_datetime", "TIMESTAMP"),
                bigquery.SchemaField("tpep_dropoff_datetime", "TIMESTAMP"),
                bigquery.SchemaField("pickup_date", "DATE"),
            ]

        job_config = bigquery.LoadJobConfig(**job_config_kwargs)
        logger.info("Exporting %d rows -> %s", len(df), table_id)
        sandbox_fallback_needed = False
        try:
            load_job = client.load_table_from_dataframe(
                df, table_id, job_config=job_config
            )
            load_job.result()
            dest_table = client.get_table(table_id)
            if (
                table_name == "fact_table"
                and len(df) > 0
                and int(dest_table.num_rows) == 0
                and os.getenv("BQ_ENABLE_PARTITIONING", "auto").strip().lower()
                == "auto"
            ):
                sandbox_fallback_needed = True
        except Exception as exc:
            if (
                table_name == "fact_table"
                and os.getenv("BQ_ENABLE_PARTITIONING", "auto").strip().lower()
                == "auto"
                and "sandbox mode" in str(exc).lower()
            ):
                sandbox_fallback_needed = True
            else:
                raise

        if sandbox_fallback_needed:
            logger.warning(
                "BigQuery Sandbox enforces a 60-day partition expiration on historical "
                "pickup_date partitions. Recreating fact_table clustered by "
                "pickup_location_id without date partitioning."
            )
            client.delete_table(table_id, not_found_ok=True)
            fallback_config = bigquery.LoadJobConfig(
                write_disposition=write_disposition,
                clustering_fields=["pickup_location_id"],
                schema=[bigquery.SchemaField("pickup_date", "DATE")],
            )
            client.load_table_from_dataframe(
                df, table_id, job_config=fallback_config
            ).result()
            dest_table = client.get_table(table_id)
        exported_counts[table_name] = int(dest_table.num_rows)
        logger.info(
            "Successfully loaded %s (%d total rows in BigQuery).",
            table_id,
            dest_table.num_rows,
        )

    return exported_counts
