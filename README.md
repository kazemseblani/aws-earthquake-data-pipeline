# AWS Earthquake Data Pipeline

![CI](https://github.com/mirzakazem/aws-earthquake-data-pipeline/actions/workflows/ci.yml/badge.svg)

A scheduled ELT pipeline on AWS. It pulls daily earthquake events from the public USGS API, lands them in S3, cleans them with PySpark on AWS Glue, and loads a star schema in Amazon Redshift Serverless with automated data quality checks. The infrastructure is defined in Terraform.

The data is public domain ([USGS Earthquake Catalog](https://earthquake.usgs.gov/fdsnws/event/1/)). This is a portfolio project built from scratch for demonstration.

## Architecture

```mermaid
flowchart LR
    A[USGS API] --> B[Glue Python shell<br/>ingest]
    B --> C[(S3 raw<br/>JSON by day)]
    C --> D[Glue PySpark<br/>clean, dedupe]
    D --> E[(S3 curated<br/>Parquet by date)]
    E --> F[Redshift Serverless<br/>COPY and star schema]
    F --> G[SQL data<br/>quality checks]
```

A Glue Workflow chains the three jobs (ingest, transform, load and checks). The schedule is off by default.

## Status

| Part | Verified how |
|---|---|
| Ingestion (retries, pagination guard, S3 or local output) | Unit tests with a mocked API, run in CI |
| PySpark transform (flatten, validate, dedupe, Parquet) | Tests on real Spark with synthetic data, run in CI |
| SQL runner (templating, statement splitting) | Unit tests, run in CI |
| Terraform | `fmt` and `validate` in CI |
| Redshift SQL and the deployed AWS workflow | **Not run end to end.** The code is written to deploy, but I did not deploy it in the account I used. |

## Repository layout

```
src/            ingest.py (API to S3 or local), run_sql.py (Redshift Data API runner)
glue_jobs/      transform.py (PySpark job)
sql/            01_schema.sql, 02_load.sql, 03_dq_checks.sql
infra/          Terraform: S3, IAM, Redshift Serverless, Glue jobs and workflow, budget
sample_data/    small synthetic GeoJSON used by the tests
tests/          pytest suite
```

## Data model

Star schema in Redshift: `fact_events` (one row per earthquake) with `dim_date` and `dim_region`, loaded through a `stg_events` staging table. Loads are idempotent: re-running a day replaces its rows instead of duplicating them.

Example query:
```sql
SELECT d.calendar_year, d.calendar_month, COUNT(*) AS events, MAX(f.magnitude) AS max_magnitude
FROM fact_events f
JOIN dim_date d ON d.date_key = f.date_key
GROUP BY 1, 2
ORDER BY 1, 2;
```

## Data quality checks

`sql/03_dq_checks.sql` runs after every load and fails the job if any check finds bad rows: empty fact table, duplicate event IDs, magnitude or depth out of range, events in the future, and orphaned dimension keys.

## Run it locally (no AWS needed)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

python -m pytest                 # unit tests (Spark tests need Java 17)
python src/ingest.py --date 2026-12-18      # writes data/raw/usgs_earthquakes/dt=.../events.json
python glue_jobs/transform.py               # writes data/curated/earthquakes/ (needs Java 17)
```

## Deploy to AWS

Use your own AWS account. The Terraform deploys to the account your credentials point to.

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars    # set budget_email
terraform init
terraform apply

aws glue start-workflow-run --name aws-earthquake-data-pipeline --region <region>
```

To run daily at 06:00 UTC, set `schedule_enabled = true` in `terraform.tfvars`.

When you are done:
```bash
terraform destroy
```

## Cost controls

- Redshift Serverless is capped at 8 RPU, with a monthly usage limit (10 RPU-hours) that deactivates compute when reached.
- Glue jobs use the smallest capacity, no retries and short timeouts.
- A monthly AWS Budget emails you at 80% actual and 100% forecasted spend.
- The schedule is disabled by default, so nothing runs unless you start it.
- `terraform destroy` removes everything, including the bucket contents.

## Design choices

- **Raw and curated layers in S3.** Raw JSON is kept as received, so the transform can be fixed and replayed.
- **Pure transform function.** `transform()` takes and returns a DataFrame, so it is tested without touching S3.
- **Latest version wins.** USGS revises events, so duplicates are resolved by the most recent `updated` timestamp.
- **Staging table plus delete-and-insert.** Keeps loads idempotent without relying on constraints Redshift does not enforce.
- **Graceful degradation.** Ingestion writes locally when `boto3` or a bucket is not available.

## Possible next steps

- Incremental processing instead of reading all raw days on each run.
- Alerting on workflow failure (EventBridge and SNS).
- A dashboard on top of the star schema.

## Data source

USGS Earthquake Hazards Program, public domain.