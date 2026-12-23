# 03 — Staging Models and Lineage

**Suites at the Database | dbt Incremental Models, Snapshots and Data Quality**

## Architecture and source configuration

![Staging architecture](images/staging_layer_architecture.png)

The staging models are views in `SUITES_AT_THE_DATABASE.STAGING`, owned by `SATD_DBT_ROLE`. They preserve source grain, keys and timestamps, with no filtering, deduplication or aggregation. The custom schema macro routes models directly to STAGING.

| Logical source | Physical table in SUITES_AT_THE_DATABASE.RAW | Model |
|---|---|---|
| hotel_raw.customers | RAW_CUSTOMERS | stg_customers |
| hotel_raw.reservations | RAW_RESERVATIONS | stg_reservations |

Source definitions: [sources.yml](../suites_at_the_database/models/staging/sources.yml). `dbt parse --no-partial-parse` returned exit code 0; `dbt ls --resource-type source --output name` listed both sources. Model registration returned exit code 0 and found two models, two sources and 569 macros. Unused configuration warnings for marts and snapshots are expected until those resources exist.

## Model transformations and compiled SQL

Models use explicit column selection, TRIM for whitespace, LOWER for email, UPPER for categorical fields, and CAST for dates, timestamps and numeric precision. The original SQL files use `source('hotel_raw', 'customers')` and `source('hotel_raw', 'reservations')` respectively instead of hardcoded relations.

`dbt compile --select stg_customers stg_reservations` returned exit code 0. Both compiled files were inspected.

### Customer model

[Model SQL](../suites_at_the_database/models/staging/stg_customers.sql)

```sql
SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(first_name) AS first_name,
    TRIM(last_name) AS last_name,
    LOWER(TRIM(email)) AS email,
    TRIM(city) AS city,
    UPPER(TRIM(state)) AS state,
    UPPER(TRIM(country)) AS country,
    UPPER(TRIM(loyalty_tier)) AS loyalty_tier,
    UPPER(TRIM(customer_status)) AS customer_status,
    CAST(created_at AS TIMESTAMP_NTZ) AS created_at,
    CAST(updated_at AS TIMESTAMP_NTZ) AS updated_at,
    CAST(loaded_at AS TIMESTAMP_NTZ) AS loaded_at
FROM SUITES_AT_THE_DATABASE.RAW.RAW_CUSTOMERS
```

### Reservation model

[Model SQL](../suites_at_the_database/models/staging/stg_reservations.sql)

```sql
SELECT
    TRIM(reservation_id) AS reservation_id,
    TRIM(customer_id) AS customer_id,
    UPPER(TRIM(room_type)) AS room_type,
    CAST(booking_date AS DATE) AS booking_date,
    CAST(check_in_date AS DATE) AS check_in_date,
    CAST(check_out_date AS DATE) AS check_out_date,
    CAST(num_guests AS INTEGER) AS num_guests,
    CAST(nightly_rate AS NUMBER(10,2)) AS nightly_rate,
    CAST(total_amount AS NUMBER(12,2)) AS total_amount,
    UPPER(TRIM(reservation_status)) AS reservation_status,
    UPPER(TRIM(booking_channel)) AS booking_channel,
    CAST(created_at AS TIMESTAMP_NTZ) AS created_at,
    CAST(updated_at AS TIMESTAMP_NTZ) AS updated_at,
    CAST(loaded_at AS TIMESTAMP_NTZ) AS loaded_at
FROM SUITES_AT_THE_DATABASE.RAW.RAW_RESERVATIONS
```

## Execution evidence

Command: `dbt run --select stg_customers stg_reservations`

```text
16:42:20  Running with dbt=1.12.8
16:42:20  Registered adapter: snowflake=1.12.6
16:42:21  Found 2 models, 2 sources, 569 macros
16:42:21  Concurrency: 4 threads (target='dev')
16:42:22  2 of 2 START sql view model STAGING.stg_reservations ........................... [RUN]
16:42:22  1 of 2 START sql view model STAGING.stg_customers .............................. [RUN]
16:42:24  2 of 2 OK created sql view model STAGING.stg_reservations ...................... [SUCCESS 1 in 1.52s]
16:42:24  1 of 2 OK created sql view model STAGING.stg_customers ......................... [SUCCESS 1 in 1.53s]
16:42:25  Finished running 2 view models in 0 hours 0 minutes and 4.06 seconds (4.06s).
16:42:25  Completed successfully
16:42:25  Done. PASS=2 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=2
Exit code: 0
```

Selected log lines; two expected unused configuration warnings omitted. The total includes overhead and concurrent execution; this is not a performance benchmark.

![Execution performance](images/staging_model_execution_performance.png)

## Snowflake validation

All seven manual validation queries were executed using `SATD_DBT_ROLE` with secondary roles disabled. [Validation SQL](../validations/validate_staging_models.sql).

![Validation scorecard](images/staging_validation_scorecard.png)

### 1. Object materialization and ownership

| Database | Schema | Object | Type | Owner |
|---|---|---|---|---|
| SUITES_AT_THE_DATABASE | STAGING | STG_CUSTOMERS | VIEW | SATD_DBT_ROLE |
| SUITES_AT_THE_DATABASE | STAGING | STG_RESERVATIONS | VIEW | SATD_DBT_ROLE |

### 2. Row count reconciliation

| Entity | RAW | STAGING | Difference |
|---|---:|---:|---:|
| Customers | 1000 | 1000 | 0 |
| Reservations | 10000 | 10000 | 0 |

![Row reconciliation](images/staging_row_count_reconciliation.png)

### 3. Column definitions

All columns were reported nullable. TEXT lengths below are the reported view metadata, not actual value lengths.

| Customer column | Type |
|---|---|
| CUSTOMER_ID | TEXT(20) |
| FIRST_NAME | TEXT(100) |
| LAST_NAME | TEXT(100) |
| EMAIL | TEXT(255) |
| CITY | TEXT(100) |
| STATE | TEXT(300) |
| COUNTRY | TEXT(300) |
| LOYALTY_TIER | TEXT(60) |
| CUSTOMER_STATUS | TEXT(60) |
| CREATED_AT | TIMESTAMP_NTZ |
| UPDATED_AT | TIMESTAMP_NTZ |
| LOADED_AT | TIMESTAMP_NTZ |

| Reservation column | Type |
|---|---|
| RESERVATION_ID | TEXT(20) |
| CUSTOMER_ID | TEXT(20) |
| ROOM_TYPE | TEXT(90) |
| BOOKING_DATE | DATE |
| CHECK_IN_DATE | DATE |
| CHECK_OUT_DATE | DATE |
| NUM_GUESTS | NUMBER(38,0) |
| NIGHTLY_RATE | NUMBER(10,2) |
| TOTAL_AMOUNT | NUMBER(12,2) |
| RESERVATION_STATUS | TEXT(60) |
| BOOKING_CHANNEL | TEXT(90) |
| CREATED_AT | TIMESTAMP_NTZ |
| UPDATED_AT | TIMESTAMP_NTZ |
| LOADED_AT | TIMESTAMP_NTZ |

The seven UPPER expressions have inferred widths three times their original declared widths. This is consistent with accommodating Unicode case expansion; actual values need not expand. No additional string casts were introduced because strict width contracts are outside the assignment scope. All 26 columns and numeric precision are as intended.

### 4–6. Key integrity, string standardization and timestamps

| Model | Rows | Unique keys | Duplicate excess | Null keys | Standardization violations | Matched rows | Timestamp mismatches |
|---|---:|---:|---:|---:|---:|---:|---:|
| STG_CUSTOMERS | 1000 | 1000 | 0 | 0 | 0 | 1000 | 0 |
| STG_RESERVATIONS | 10000 | 10000 | 0 | 0 | 0 | 10000 | 0 |

![Data integrity](images/staging_data_integrity_summary.png)

### 7. Initial watermark

| MAX(UPDATED_AT) | DATEADD(DAY,-3,MAX(UPDATED_AT)) |
|---|---|
| 2026-12-01 00:00:00.000 | 2026-11-28 00:00:00.000 |

![Incremental readiness](images/staging_incremental_readiness.png)

The timestamps match RAW. The future incremental target will use its own maximum updated_at and an inclusive three-day lookback. No incremental checkpoint exists yet. The loaded_at field is a simulated ingestion timestamp.

## Documentation and lineage

`dbt docs generate` built the catalog successfully. Artifact sizes reported locally:

| Artifact | Bytes |
|---|---:|
| manifest.json | 712174 |
| catalog.json | 7646 |
| index.html | 1818461 |

The actual lineage screenshot from `dbt docs serve --port 8080` shows two source nodes, two model nodes and two correct dependencies.

![Actual dbt lineage screenshot](images/dbt_staging_lineage.png)

Generated target artifacts remain ignored by Git.

## Conclusion and limitations

Both views compiled and executed successfully. All seven manual validation queries passed, preserving 11,000 source records and all matched source timestamps. Staging intentionally does not remove invalid records or duplicates so later tests can expose quality failures. The initial synthetic data was relatively clean; standardization checks do not demonstrate recovery from deliberately malformed inputs. These checks are not formal dbt data tests or exhaustive row-by-row reconciliation of every field. Incremental processing, snapshot history, formal tests and failure propagation remain to be demonstrated in subsequent steps.
