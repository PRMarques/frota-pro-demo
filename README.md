# Frota Pro | Data Engineering Portfolio

## Overview

An end-to-end data engineering project focused on
industrial fleet and fuel management.

All demonstration records are generated synthetically.
No real customer datasets or credentials are included.

## Architecture

```mermaid
flowchart TD
    A[Synthetic Data Generator] --> B[Bronze - JSON]
    B --> C[Python Transformation]
    C --> D[Silver - Parquet]
    D --> E[Dimensional Loading]
    E --> F[Gold - PostgreSQL]
    F --> G[Data Quality Validation]
```

## Technology Stack

- Python 3.12
- Pandas
- Apache Parquet
- PostgreSQL 16
- Docker Compose
- SQL
- Git and GitHub

## Engineering Features

- Medallion architecture
- Deterministic synthetic data generation
- Data normalization and deduplication
- Dimensional modeling
- Surrogate keys
- Referential integrity
- UPSERT operations
- Business rule reconciliation
- Automated data quality checks
- Reproducible execution

## Benchmark

| Metric | Result |
|---|---:|
| Bronze JSON files | 730 |
| Synthetic fueling events | 50,000 |
| Operational units | 5 |
| Equipment | 100 |
| Fuel consumption movements | 46,990 |
| Fuel transfer movements | 2,105 |
| Total fact table rows | 99,095 |
| Duplicate fueling IDs | 0 |
| Total pipeline execution | 142.84 seconds |

### Execution Time

| Stage | Seconds |
|---|---:|
| Database setup | 0.29 |
| Bronze generation | 9.91 |
| Silver transformation | 10.46 |
| Gold loading | 121.62 |
| Data quality validation | 0.55 |

Results measured in a local Windows environment.
Execution times may vary according to hardware.

## Business Rules

The pipeline distinguishes:

- Fuel consumption: 46,990 events
- Fuel transfers: 2,105 events
- External fueling: 531 events
- Ambiguous movements: 374 events

External and ambiguous events are preserved in the
fueling fact table but excluded from internal inventory
movements.

## Data Quality

- Unique source identifiers
- Mandatory product references
- Valid operational unit references
- Synthetic data verification
- Expected fact table counts
- Movement duplication checks

## Getting Started

Requirements:

- Python 3.12
- Docker with Docker Compose
- Git

### Windows PowerShell

```powershell
git clone https://github.com/PRMarques/frota-pro-demo.git
cd frota-pro-demo

Copy-Item .env.example .env

python -m venv .venv

.\.venv\Scripts\python.exe -m pip install -r requirements.txt

docker compose up -d --wait

.\.venv\Scripts\python.exe -u demo/run_pipeline.py
```

Expected output:

```text
SILVER VALIDATION PASSED
GOLD VALIDATION PASSED
PIPELINE COMPLETED SUCCESSFULLY
```

## Future Improvements

- Batch loading optimization
- Incremental processing demonstration
- Automated integration testing
- CI/CD with Jenkins
- Pipeline observability

## Author

Paulo Renato Marques

Data Engineering | Industrial Operations | Business Intelligence

LinkedIn:
https://www.linkedin.com/in/paulo-renato-marques/

## Automated Integration Test

The idempotency test reloads the Gold layer and compares
row counts and full-row hashes before and after processing.

Results:

- Fueling fact rows: 50,000
- Movement fact rows: 49,095
- Fact table contents unchanged
- Test execution: 110.256 seconds
- Status: PASSED

Run the test after executing the main pipeline:

    python -m unittest discover -s tests -v

## Continuous Integration

A Jenkinsfile is provided for a Windows agent with
Python 3.12, Docker and Docker Compose.

Stages:

- Checkout
- Environment setup
- Infrastructure
- Data pipeline
- Idempotency test

The Jenkins configuration has not yet been validated
on a running Jenkins server.

## Jenkins CI - Validated Execution

Validation date: 2026-12-21
Build status: SUCCESS

| Metric | Result |
|---|---:|
| Synthetic records | 50,000 |
| JSON files | 730 |
| Processing errors | 0 |
| Silver records | 50,000 |
| Fueling fact records | 50,000 |
| Movement fact records | 49,095 |
| Bronze generation | 9.39 s |
| Silver transformation | 10.60 s |
| Gold loading | 149.26 s |
| Total pipeline | 170.26 s |
| Idempotency test | PASSED |
| Idempotency test duration | 141.74 s |

The Jenkins pipeline successfully executed the ETL,
data quality checks, idempotency test and Docker cleanup.

Gold loading represents 87.7% of processing time.
Batch loading is a potential optimization.

Current CI execution is manually triggered.
Continuous deployment is not implemented.

