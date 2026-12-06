# Uber / NYC TLC Data Analytics Platform on GCP

An end-to-end, low-cost data engineering pipeline that ingests real NYC TLC Yellow Taxi / Uber trip records into **Google Cloud Storage (GCS)**, orchestrates data cleaning, quality validation, and star-schema modeling with **Mage AI**, provisions and stores the dimensional warehouse in **Google BigQuery** via **Terraform**, and powers a 7-visual executive dashboard in **Looker Studio**.

---

## Architecture Diagram

```text
+------------------------+       +-----------------------------------+
|  NYC TLC Open Data     |       |  Local Python Ingestion           |
|  data/uber_data.csv    | ----> |  src/ingest/upload_to_gcs.py      |
|  taxi_zone_lookup.csv  |       |  (Year/Month partitioning if big) |
+------------------------+       +-----------------+-----------------+
                                                   |
                                                   v
                                 +-----------------------------------+
                                 |  Google Cloud Storage (Standard)  |
                                 |  gs://<project>-uber-raw/         |
                                 +-----------------+-----------------+
                                                   |
                                                   v
+--------------------------------------------------------------------+
|  Mage AI (Local Orchestrator @ http://localhost:6789)              |
|  Schedule: Daily at 02:00 AM UTC (0 2 * * *)                       |
|                                                                    |
|  [load_uber_from_gcs] --> [transform_uber_data] --> [export_to_bq] |
|   (GCS CSV Loader)         (Pandas Star Schema +     (BigQuery     |
|                             5% Bad-Row Quality Gate)  Loader)      |
+--------------------------------------------------+-----------------+
                                                   |
                                                   v
+--------------------------------------------------------------------+
|  Google BigQuery Warehouse (`uber_analytics`)                      |
|  Provisioned by Terraform (`terraform/main.tf`)                    |
|                                                                    |
|  Dimensions: datetime_dim, passenger_count_dim, trip_distance_dim, |
|              rate_code_dim, payment_type_dim, pickup_location_dim, |
|              dropoff_location_dim                                  |
|  Fact Table: fact_table (PARTITION BY pickup_date,                 |
|                          CLUSTER BY pickup_location_id)            |
+--------------------------------------------------+-----------------+
                                                   |
                                                   v
                                 +-----------------------------------+
                                 |  Looker Studio Dashboard          |
                                 |  7 Visuals + 3 Global Filters     |
                                 |  (dashboards/looker_studio/)      |
                                 +-----------------------------------+
```

---

## Project Structure

```text
uber-data-analytics-gcp/
├── .env.example
├── .gitignore
├── README.md
├── pytest.ini
├── requirements.txt
├── data/
│   ├── uber_data.csv                  # 5,000 real NYC TLC Yellow Taxi rows (Jan 2023)
│   └── taxi_zone_lookup.csv           # Official NYC TLC Taxi Zone lookup (265 zones)
├── docs/
│   └── data_model.md                  # dbt-style star schema ERD & column dictionary
├── dashboards/
│   ├── streamlit_app.py               # Optional local interactive dashboard (BigQuery + CSV)
│   ├── looker/                        # LookML model, view, and dashboard-as-code
│   │   ├── uber_analytics.model.lkml
│   │   ├── uber_analytics_dashboard_view.view.lkml
│   │   └── uber_trip_analytics.dashboard.lookml
│   └── looker_studio/
│       ├── dashboard_spec.json        # Machine-readable dashboard specification
│       └── dashboard_spec.md          # Visual specs, Custom SQL, & import steps
├── mage/
│   ├── io_config.yaml                 # Env-var-driven GCP auth config
│   ├── metadata.yaml                  # Mage project metadata (uber_project)
│   ├── data_loaders/
│   │   └── load_uber_from_gcs.py
│   ├── transformers/
│   │   └── transform_uber_data.py
│   ├── data_exporters/
│   │   └── export_uber_to_bigquery.py
│   └── pipelines/
│       ├── uber_pipeline.yaml         # Pipeline definition + 2 AM daily schedule
│       └── uber_pipeline/
│           ├── metadata.yaml
│           └── triggers.yaml
├── sql/
│   └── bigquery/
│       ├── create_tables.sql
│       ├── top_pickup_zones.sql
│       ├── revenue_by_payment_type.sql
│       ├── average_trip_by_hour.sql
│       ├── trip_distance_vs_fare.sql
│       └── peak_hours_weekday_vs_weekend.sql
├── src/
│   ├── ingest/
│   │   └── upload_to_gcs.py           # Raw CSV -> GCS uploader (with year/month partitioning)
│   └── transform/
│       └── transformer.py             # Cleaning, quality checks, and star schema builder
├── terraform/
│   ├── main.tf                        # GCS buckets, BigQuery dataset & star-schema tables
│   ├── outputs.tf
│   ├── terraform.tfvars.example
│   └── variables.tf
└── tests/
    └── test_transform.py              # Pytest unit & integration tests
```

---

## 1. Local Setup

```bash
cd uber-data-analytics-gcp
python -m venv .venv

# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your `GCP_PROJECT_ID`, `GCS_BUCKET_RAW`, and `GOOGLE_APPLICATION_CREDENTIALS` path. Never commit `.env` or JSON key files.

---

## 2. Create a GCP Service Account

Run the following `gcloud` commands (or create via **IAM & Admin -> Service Accounts** in the GCP Console):

```bash
export GCP_PROJECT_ID="your-gcp-project-id"
export SA_NAME="uber-etl-runner"
export SA_EMAIL="${SA_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

# 1. Enable required APIs
gcloud services enable storage.googleapis.com bigquery.googleapis.com --project="${GCP_PROJECT_ID}"

# 2. Create the service account
gcloud iam service-accounts create "${SA_NAME}" \
  --display-name="Uber Analytics ETL Service Account" \
  --project="${GCP_PROJECT_ID}"

# 3. Grant least-privilege Storage + BigQuery roles
gcloud projects add-iam-policy-binding "${GCP_PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/storage.admin"

gcloud projects add-iam-policy-binding "${GCP_PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/bigquery.dataEditor"

gcloud projects add-iam-policy-binding "${GCP_PROJECT_ID}" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/bigquery.jobUser"

# 4. Download JSON key to a secure location outside the repo
mkdir -p ~/.gcp
gcloud iam service-accounts keys create ~/.gcp/uber-etl-key.json \
  --iam-account="${SA_EMAIL}"
```

Update `.env`:

```ini
GCP_PROJECT_ID=your-gcp-project-id
GCS_BUCKET_RAW=your-gcp-project-id-uber-raw
GOOGLE_APPLICATION_CREDENTIALS=/home/<user>/.gcp/uber-etl-key.json
```

---

## 3. Deploy GCP Infrastructure with Terraform

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Update project_id in terraform.tfvars

terraform init
terraform plan
terraform apply
```

This provisions:
- `gs://<project_id>-uber-raw` (GCS Standard bucket with 90-day Nearline lifecycle)
- `gs://<project_id>-uber-processed` (GCS Standard staging bucket)
- BigQuery dataset `uber_analytics`
- All 7 dimension tables + `fact_table` (daily partitioned on `pickup_date`, clustered on `pickup_location_id`)

---

## 4. Upload Raw Data to GCS

```bash
# Single file upload -> gs://<project>-uber-raw/uber_data.csv
python -m src.ingest.upload_to_gcs

# Force year/month partitioning -> gs://<project>-uber-raw/raw/year=YYYY/month=MM/uber_data.csv
python -m src.ingest.upload_to_gcs --force-partition
```

Files larger than `GCS_PARTITION_THRESHOLD_MB` (default `100` MB) are automatically chunked and partitioned by `year=YYYY/month=MM`.

---

## 5. Run the Mage AI Pipeline Locally

Running Mage locally avoids cloud VM costs while orchestrating GCS -> BigQuery end-to-end:

```bash
# From the repository root:
# Option A (pointing Mage directly at the project folder):
mage start mage

# Option B (using the exact `uber_project` name via symlink or directory):
# On Linux/macOS: ln -s mage uber_project && mage start uber_project
# On Windows (PowerShell): New-Item -ItemType Junction -Path uber_project -Target mage; mage start uber_project
mage start uber_project
```

1. Open **`http://localhost:6789`** in your browser.
2. Navigate to **Pipelines** -> **`uber_pipeline`**.
3. Inspect the 3-block DAG: `load_uber_from_gcs` -> `transform_uber_data` -> `export_uber_to_bigquery`.
4. Click **Run@once** to execute immediately, or rely on the active **`daily_uber_etl_2am`** trigger (`0 2 * * *`).

> **Local dry-run without GCP credentials**: Set `USE_LOCAL_DATA=true` and `DRY_RUN=true` in `.env` to execute the loader and transformer against `data/uber_data.csv`.

---

## 6. Query BigQuery

Use the **BigQuery Studio** SQL Workspace or `bq query` CLI with the scripts in [`sql/bigquery/`](./sql/bigquery/):

```bash
bq query --use_legacy_sql=false < sql/bigquery/top_pickup_zones.sql
bq query --use_legacy_sql=false < sql/bigquery/revenue_by_payment_type.sql
bq query --use_legacy_sql=false < sql/bigquery/average_trip_by_hour.sql
bq query --use_legacy_sql=false < sql/bigquery/trip_distance_vs_fare.sql
bq query --use_legacy_sql=false < sql/bigquery/peak_hours_weekday_vs_weekend.sql
```

See [`docs/data_model.md`](./docs/data_model.md) for the star schema diagram and table definitions.

---

## 7. Open the Dashboards

- **Live Looker Studio Dashboard:** https://lookerstudio.google.com/reporting/f2bb949b-21b9-4072-9a83-03d33de116fc/page/TlJ0C
- **Looker Studio Spec:** Follow [`dashboards/looker_studio/dashboard_spec.md`](./dashboards/looker_studio/dashboard_spec.md) and [`dashboards/looker_studio/dashboard_spec.json`](./dashboards/looker_studio/dashboard_spec.json) to recreate or customize the 7 visuals and 3 global filters (`pickup_date`, `pickup_zone`, `payment_name`).
- **Looker (LookML) Code:** [`dashboards/looker/`](./dashboards/looker/) contains `.model.lkml`, `.view.lkml`, and `.dashboard.lookml` definitions.
- **Local Streamlit Dashboard:**
  ```bash
  streamlit run dashboards/streamlit_app.py --server.port 8501
  ```

---

## 8. Cost Estimate (Low-Cost / Sandbox Friendly)

| Service | Tier / Configuration | Free Tier Allowance | Estimated Monthly Cost (Sample / 1M rows) |
|---|---|---|---|
| **Google Cloud Storage** | Standard (`us-central1`) | 5 GB/month (Always Free in `us-east1`/`us-west1`/`us-central1`) | **\$0.00** (or ~\$0.02/GB/mo beyond free tier) |
| **BigQuery Storage** | On-demand active storage | First 10 GB/month free | **\$0.00** (~5 MB for sample, ~150 MB for 1M rows) |
| **BigQuery Queries** | On-demand (partitioned + clustered) | First 1 TB scanned/month free (Sandbox & standard billing) | **\$0.00** (partition pruning keeps scans in MBs) |
| **Mage AI Orchestration** | Local Docker / Python (`localhost:6789`) | Runs on developer workstation | **\$0.00** (no GCE VM required) |
| **Looker Studio** | Standard BI | Free with Google account | **\$0.00** |

**Total estimated cost for development & portfolio workloads: \$0.00/month** within GCP free tier limits.

---

## 9. Run Tests

```bash
pytest -v
```
