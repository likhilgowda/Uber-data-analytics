<div align="center">
  <img src="docs/assets/logo.png" alt="Uber Data Analytics Logo" width="420" />

  <h1>Uber / NYC TLC Data Analytics Platform on GCP</h1>

  <p>
    <strong>An end-to-end cloud data engineering pipeline transforming raw NYC TLC Yellow Taxi trip records into a BigQuery star schema, orchestrated by Mage AI, provisioned with Terraform, and visualized in Looker Studio.</strong>
  </p>

  <p>
    <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" alt="Python 3.11" />
    <img src="https://img.shields.io/badge/Google%20BigQuery-Warehouse-4285F4?logo=googlebigquery&logoColor=white" alt="BigQuery" />
    <img src="https://img.shields.io/badge/Google%20Cloud%20Storage-Raw%20Layer-4285F4?logo=googlecloudstorage&logoColor=white" alt="GCS" />
    <img src="https://img.shields.io/badge/Mage%20AI-Orchestration-6B4FBB" alt="Mage AI" />
    <img src="https://img.shields.io/badge/Terraform-IaC-7B42BC?logo=terraform&logoColor=white" alt="Terraform" />
    <img src="https://img.shields.io/badge/Looker%20Studio-BI%20Dashboard-4285F4?logo=looker&logoColor=white" alt="Looker Studio" />
  </p>

  <p>
    <a href="https://lookerstudio.google.com/reporting/f2bb949b-21b9-4072-9a83-03d33de116fc/page/TlJ0C"><strong>Live Looker Studio Dashboard</strong></a>
    &nbsp;•&nbsp;
    <a href="docs/data_model.md"><strong>Star Schema Data Model</strong></a>
    &nbsp;•&nbsp;
    <a href="dashboards/looker_studio/dashboard_spec.md"><strong>Dashboard Spec</strong></a>
    &nbsp;•&nbsp;
    <a href="sql/bigquery/"><strong>BigQuery SQL</strong></a>
  </p>
</div>

---

## Architecture & Pipeline Flow

![End-to-End Uber Data Analytics Pipeline Architecture](docs/assets/architecture_flow.jpg)

| Stage | Component | Responsibility |
|---|---|---|
| **1. Data Source** | `data/uber_data.csv`, `data/taxi_zone_lookup.csv` | 5,000 real NYC TLC Yellow Taxi trip records (Jan 2023) + 265 official NYC taxi zones |
| **2. Ingestion & Storage** | `src/ingest/upload_to_gcs.py` -> **GCS Standard** | Uploads raw CSV to `gs://<project>-uber-raw/uber_data.csv` with automatic `year=YYYY/month=MM` partitioning for large files |
| **3. Orchestration & ETL** | **Mage AI** (`mage/pipelines/uber_pipeline.yaml`) | Scheduled daily at `02:00 AM UTC` (`0 2 * * *`); parses timestamps, deduplicates, enforces a **5% bad-row quality gate**, and models the star schema |
| **4. Data Warehouse** | **Google BigQuery** (`uber_analytics`) | Star schema (`fact_table` + 7 dimension tables + `uber_analytics_dashboard_view`), partitioned by `pickup_date` and clustered by `pickup_location_id` |
| **5. SQL Analytics** | `sql/bigquery/*.sql` | Analytical queries for top pickup zones, payment revenue split, hourly demand, distance-vs-fare correlation, and weekday vs. weekend peaks |
| **6. Visualization** | **Looker Studio** / **LookML** / **Streamlit** | 7-visual executive dashboard + 3 interactive filters (`pickup_date`, `pickup_zone`, `payment_name`) |

---

## Key Metrics (Verified Live in BigQuery & Looker Studio)

- **Validated Trips (`fact_table`):** `4,780` rows (`220` bad rows rejected = `4.40%` <= `5.00%` threshold)
- **Total Revenue:** `$130,510.79`
- **Average Fare:** `$18.51` | **Average Trip Distance:** `3.35 mi`
- **Top Pickup Zone:** JFK Airport (`246` trips, `$19,206.17` revenue)
- **Payment Split:** Credit Card `84.4%` (`$110,152.54`) vs. Cash `15.0%` (`$19,538.55`)

---

## Star Schema (`uber_analytics`)

See [`docs/data_model.md`](docs/data_model.md) for the full dbt-style ERD diagram and column dictionary.

```text
                       +-----------------------+
                       |     datetime_dim      |
                       +-----------+-----------+
                                   |
+---------------------+            |            +-----------------------+
| passenger_count_dim +----+       |       +----+     rate_code_dim     |
+---------------------+    |       |       |    +-----------------------+
                           v       v       v
+---------------------+  +-------------------+  +-----------------------+
|  trip_distance_dim  +->|    fact_table     |<-+   payment_type_dim    |
+---------------------+  +---+-----------+---+  +-----------------------+
                             ^           ^
                             |           |
           +-----------------+--+     +--+------------------+
           | pickup_location_dim|     |dropoff_location_dim |
           +--------------------+     +---------------------+
```

---

## Project Structure

```text
uber-data-analytics-gcp/
├── .env.example                           # Environment variable template (no secrets)
├── .gitignore
├── .streamlit/
│   └── config.toml                        # Streamlit dark theme configuration
├── pytest.ini
├── requirements.txt                       # Core pipeline, tests, & Streamlit Cloud deps
├── requirements-mage.txt                  # Optional Mage AI orchestrator dependencies
├── README.md
├── data/
│   ├── uber_data.csv                      # 5,000 real NYC TLC Yellow Taxi rows (Jan 2023)
│   └── taxi_zone_lookup.csv               # Official NYC TLC Taxi Zone lookup (265 zones)
├── docs/
│   ├── assets/
│   │   ├── logo.png
│   │   └── architecture_flow.jpg
│   └── data_model.md                      # Star schema ERD & column dictionary
├── dashboards/
│   ├── streamlit_app.py                   # Optional local interactive dashboard
│   ├── looker/                            # LookML model, view, and dashboard-as-code
│   │   ├── uber_analytics.model.lkml
│   │   ├── uber_analytics_dashboard_view.view.lkml
│   │   └── uber_trip_analytics.dashboard.lookml
│   └── looker_studio/
│       ├── dashboard_spec.json            # Looker Studio dashboard specification
│       └── dashboard_spec.md              # Visual definitions, Custom SQL, & setup guide
├── mage/
│   ├── io_config.yaml                     # Env-var-driven GCP credentials config
│   ├── metadata.yaml                      # Mage project metadata (uber_project)
│   ├── data_loaders/load_uber_from_gcs.py
│   ├── transformers/transform_uber_data.py
│   ├── data_exporters/export_uber_to_bigquery.py
│   └── pipelines/
│       ├── uber_pipeline.yaml             # Pipeline DAG + 2:00 AM daily schedule
│       └── uber_pipeline/
│           ├── metadata.yaml
│           └── triggers.yaml
├── sql/bigquery/
│   ├── create_tables.sql                  # BigQuery DDL for dims & fact_table
│   ├── top_pickup_zones.sql
│   ├── revenue_by_payment_type.sql
│   ├── average_trip_by_hour.sql
│   ├── trip_distance_vs_fare.sql
│   └── peak_hours_weekday_vs_weekend.sql
├── src/
│   ├── ingest/upload_to_gcs.py            # Raw CSV -> GCS uploader with year/month partitioning
│   └── transform/transformer.py           # Data cleaning, quality checks, & star schema builder
├── terraform/
│   ├── main.tf                            # GCS buckets, BigQuery dataset, & star-schema tables
│   ├── outputs.tf
│   ├── terraform.tfvars.example
│   └── variables.tf
└── tests/
    └── test_transform.py                  # Unit & end-to-end pipeline tests
```

---

## Quickstart & Deployment

### 1. Local Environment Setup

```bash
git clone https://github.com/likhilgowda/Uber-data-analytics.git
cd Uber-data-analytics

python -m venv .venv
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

### 2. GCP Authentication (Service Account or ADC)

**Option A — Application Default Credentials (Quickest for local dev):**

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_GCP_PROJECT_ID
```

**Option B — Service Account JSON Key (Recommended for automation):**

Replace `YOUR_GCP_PROJECT_ID` with your actual project ID (works in both Bash and PowerShell):

```bash
gcloud services enable storage.googleapis.com bigquery.googleapis.com --project=YOUR_GCP_PROJECT_ID

gcloud iam service-accounts create uber-etl-runner \
  --display-name="Uber Analytics ETL" \
  --project=YOUR_GCP_PROJECT_ID

gcloud projects add-iam-policy-binding YOUR_GCP_PROJECT_ID \
  --member="serviceAccount:uber-etl-runner@YOUR_GCP_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.admin"

gcloud projects add-iam-policy-binding YOUR_GCP_PROJECT_ID \
  --member="serviceAccount:uber-etl-runner@YOUR_GCP_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/bigquery.dataEditor"

gcloud projects add-iam-policy-binding YOUR_GCP_PROJECT_ID \
  --member="serviceAccount:uber-etl-runner@YOUR_GCP_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/bigquery.jobUser"

gcloud iam service-accounts keys create uber-etl-key.json \
  --iam-account=uber-etl-runner@YOUR_GCP_PROJECT_ID.iam.gserviceaccount.com
```

Move `uber-etl-key.json` outside the repo, then set `GCP_PROJECT_ID`, `GCS_BUCKET_RAW`, and `GOOGLE_APPLICATION_CREDENTIALS` in `.env`.

### 3. Provision GCP Infrastructure with Terraform

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set your project_id
terraform init
terraform plan
terraform apply
cd ..
```

### 4. Ingest Raw Data to GCS

```bash
# Single file upload -> gs://<project>-uber-raw/uber_data.csv
python -m src.ingest.upload_to_gcs

# Force year/month partitioning -> gs://<project>-uber-raw/raw/year=YYYY/month=MM/uber_data.csv
python -m src.ingest.upload_to_gcs --force-partition
```

### 5. Run the Mage AI Pipeline

```bash
pip install -r requirements-mage.txt

# Launch Mage UI at http://localhost:6789 (default login: admin@admin.com / admin)
mage start mage

# Or execute the full DAG directly from the CLI
mage run mage uber_pipeline
```

> **Windows Note:** Use **Triggers -> Run@once** in the Mage UI or `mage run mage uber_pipeline` (Mage's interactive notebook cell Play button has an upstream Windows backslash escaping bug). For a GCP-free dry run, set `USE_LOCAL_DATA=true` and `DRY_RUN=true` in `.env`.

### 6. Query BigQuery Analytics

```bash
# macOS / Linux (Bash):
bq query --project_id=YOUR_GCP_PROJECT_ID --use_legacy_sql=false < sql/bigquery/top_pickup_zones.sql
bq query --project_id=YOUR_GCP_PROJECT_ID --use_legacy_sql=false < sql/bigquery/revenue_by_payment_type.sql
bq query --project_id=YOUR_GCP_PROJECT_ID --use_legacy_sql=false < sql/bigquery/average_trip_by_hour.sql
bq query --project_id=YOUR_GCP_PROJECT_ID --use_legacy_sql=false < sql/bigquery/trip_distance_vs_fare.sql
bq query --project_id=YOUR_GCP_PROJECT_ID --use_legacy_sql=false < sql/bigquery/peak_hours_weekday_vs_weekend.sql

# Windows (PowerShell):
Get-Content sql/bigquery/top_pickup_zones.sql -Raw | bq query --project_id=YOUR_GCP_PROJECT_ID --use_legacy_sql=false
```

### 7. Explore & Deploy the Dashboards

- **Looker Studio (Live Report):** [Open Uber / NYC TLC Trip Analytics Dashboard](https://lookerstudio.google.com/reporting/f2bb949b-21b9-4072-9a83-03d33de116fc/page/TlJ0C)
- **Looker Studio Spec:** [`dashboards/looker_studio/dashboard_spec.md`](dashboards/looker_studio/dashboard_spec.md) & [`dashboard_spec.json`](dashboards/looker_studio/dashboard_spec.json)
- **Looker (LookML) Code:** [`dashboards/looker/`](dashboards/looker/)
- **Streamlit Dashboard (Local):**
  ```bash
  streamlit run dashboards/streamlit_app.py --server.port 8501
  ```
- **Deploy to Streamlit Community Cloud:**
  1. Go to [share.streamlit.io](https://share.streamlit.io/) -> **Create app** -> select `likhilgowda/Uber-data-analytics` (`main` branch).
  2. Set **Main file path** to `dashboards/streamlit_app.py` and **Python version** to `3.11`.
  3. Deploy immediately (uses `data/uber_data.csv` out-of-the-box, or add `[gcp_service_account]` + `GCP_PROJECT_ID` in **App Settings -> Secrets** to query live BigQuery).

---

## Cost Estimate (Low-Cost / Sandbox Friendly)

| Service | Configuration | Free Tier Allowance | Monthly Cost (Dev / Sample) |
|---|---|---|---:|
| **Google Cloud Storage** | Standard (`us-central1`) | 5 GB Always Free | $0.00 |
| **BigQuery Storage** | On-demand active storage | First 10 GB/month free | $0.00 |
| **BigQuery Queries** | Partitioned + clustered on-demand | First 1 TB scanned/month free | $0.00 |
| **Mage AI** | Local execution (`localhost:6789`) | Runs locally (no GCE VM) | $0.00 |
| **Looker Studio** | Standard BI | Free with Google account | $0.00 |

---

## Testing & Verification

```bash
pytest -v
```

Covers datetime parsing, rate code & payment mappings, trip duration/speed calculations, duplicate & zero-passenger removal, 24-hour duration & 5% quality-gate failure rules, mocked GCS partitioned uploads, Looker Studio spec validation, and end-to-end Mage block execution against `data/uber_data.csv` (**10/10 tests passing**).
