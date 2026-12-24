# 04 — Incremental model implementation

**Project:** Suites at the Database | **Step:** 6 | **Scope:** initial materialization and conditional compilation

## Objective

Implement an incremental reservation fact at one row per reservation, using a unique key, target-driven three-day lookback and schema-change protection. Capture compiled SQL before and after target creation. Actual incremental MERGE and idempotency validation are deferred to Step 7.

## Model design and implementation

![Incremental architecture](images/incremental_model_architecture.png)

Model: [fct_reservations.sql](../suites_at_the_database/models/marts/fct_reservations.sql). Validation script: [validate_incremental_models.sql](../validations/validate_incremental_models.sql)

```sql
{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='reservation_id',
        on_schema_change='fail'
    )
}}

SELECT
    reservation_id,
    customer_id,
    room_type,
    booking_date,
    check_in_date,
    check_out_date,
    num_guests,
    nightly_rate,
    total_amount,
    reservation_status,
    booking_channel,
    created_at,
    updated_at,
    loaded_at
FROM {{ ref('stg_reservations') }}

{% if is_incremental() %}

WHERE updated_at >= (
    SELECT COALESCE(
        DATEADD(DAY, -3, MAX(updated_at)),
        '1900-01-01'::TIMESTAMP_NTZ
    )
    FROM {{ this }}
)

{% endif %}
```

| Registered configuration | Actual value |
|---|---|
| Database | SUITES_AT_THE_DATABASE |
| Schema | MARTS |
| Materialization | incremental |
| Strategy | merge |
| Unique key | reservation_id |
| Schema change | fail |
| Dependency | model.suites_at_the_database.stg_reservations |

`unique_key` controls matching, not an enforced uniqueness constraint. The inclusive lookback reprocesses recent rows; the 1900 fallback predates all synthetic records and handles an empty or all-null target watermark. Null source update timestamps remain excluded by the incremental predicate. Schema routing is inherited from project configuration.

## First-run evidence

Before compilation, INFORMATION_SCHEMA returned zero visible target relations. Staging contained 10,000 rows, 10,000 unique keys, zero duplicate keys, null keys or null update timestamps. Source maximum updated_at was 2026-12-01 00:00:00.000; the calculated lower boundary was 2026-11-28 00:00:00.000.

Command: `dbt compile --select fct_reservations`. Actual compiled SQL (blank lines normalized):

```sql
SELECT
    reservation_id,
    customer_id,
    room_type,
    booking_date,
    check_in_date,
    check_out_date,
    num_guests,
    nightly_rate,
    total_amount,
    reservation_status,
    booking_channel,
    created_at,
    updated_at,
    loaded_at
FROM SUITES_AT_THE_DATABASE.STAGING.stg_reservations
```

With no target table, `is_incremental()` evaluated false; all 14 columns and all source rows were selected.

## Initial execution

Command: `dbt run --select fct_reservations`.

```text
17:07:36  Running with dbt=1.12.8
17:07:36  Registered adapter: snowflake=1.12.6
17:07:36  [WARNING]: Configuration paths exist in your dbt_project.yml file which do not apply to any resources.
There are 1 unused configuration paths:
- snapshots.suites_at_the_database
17:07:37  Found 3 models, 2 sources, 569 macros
17:07:37  Concurrency: 4 threads (target='dev')
17:07:39  1 of 1 START sql incremental model MARTS.fct_reservations ...................... [RUN]
17:07:41  1 of 1 OK created sql incremental model MARTS.fct_reservations ................. [SUCCESS 10000 in 2.09s]
17:07:42  Finished running 1 incremental model in 0 hours 0 minutes and 5.00 seconds (5.00s).
17:07:42  Completed successfully
17:07:42  Done. PASS=1 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=1
```

![Initial execution](images/incremental_initial_execution.png)

The first execution creates a table rather than merging into a pre-existing target. The unused snapshot configuration warning is expected until Step 8; model summary WARN=0 is distinct from that configuration warning. Timings are one observed execution, not a benchmark.

## Initial target validation

![Validation scorecard](images/incremental_validation_scorecard.png)

Seven manual SQL validations passed under SATD_DBT_ROLE. These are not formal dbt tests.

| Validation | Observed result |
|---|---|
| Materialization | SUITES_AT_THE_DATABASE.MARTS.FCT_RESERVATIONS; BASE TABLE; owner SATD_DBT_ROLE |
| Key integrity | 10,000 rows; 10,000 unique keys; 0 duplicate keys; 0 null keys; 0 null update timestamps |
| Row reconciliation | Source 10,000; target 10,000; difference 0; retention 100.00% |
| Column definitions | 14 columns, detailed below |
| Complete record comparison | SOURCE_MINUS_TARGET = 0; TARGET_MINUS_SOURCE = 0 |
| Watermark | Minimum 2025-12-09 16:59:31.000; maximum 2026-12-01 00:00:00.000; boundary 2026-11-28 00:00:00.000 |
| Processing scope | Total 10,000; eligible 4,367; excluded 5,633 |

### Target column definitions

| Position | Column | Data type | Character length | Precision | Scale | Nullable |
|---:|---|---|---:|---:|---:|---|
| 1 | RESERVATION_ID | TEXT | 20 | — | — | YES |
| 2 | CUSTOMER_ID | TEXT | 20 | — | — | YES |
| 3 | ROOM_TYPE | TEXT | 90 | — | — | YES |
| 4 | BOOKING_DATE | DATE | — | — | — | YES |
| 5 | CHECK_IN_DATE | DATE | — | — | — | YES |
| 6 | CHECK_OUT_DATE | DATE | — | — | — | YES |
| 7 | NUM_GUESTS | NUMBER | — | 38 | 0 | YES |
| 8 | NIGHTLY_RATE | NUMBER | — | 10 | 2 | YES |
| 9 | TOTAL_AMOUNT | NUMBER | — | 12 | 2 | YES |
| 10 | RESERVATION_STATUS | TEXT | 60 | — | — | YES |
| 11 | BOOKING_CHANNEL | TEXT | 90 | — | — | YES |
| 12 | CREATED_AT | TIMESTAMP_NTZ | — | — | — | YES |
| 13 | UPDATED_AT | TIMESTAMP_NTZ | — | — | — | YES |
| 14 | LOADED_AT | TIMESTAMP_NTZ | — | — | — | YES |

Snowflake reports VARCHAR as TEXT. The inherited string widths reflect staging expressions; all columns remain nullable. Logical key integrity was validated, not enforced by physical constraints.

![Data reconciliation](images/incremental_data_reconciliation.png)

Bidirectional MINUS compares distinct full records; combined with equal counts and unique keys, zero differences establish complete initial reconciliation.

![Target watermark](images/incremental_target_watermark.png)

![Processing scope](images/incremental_processing_scope.png)

4,367 / 10,000 = 43.67% eligible; 5,633 / 10,000 = 56.33% excluded. These are qualifying row counts before source changes, not measured physical scan, runtime or cost savings.

## Incremental-run compilation

After restoring the local environment following a laptop restart, dbt debug passed and the target retained 10,000 unique rows with the same watermark and boundary. The same compile command was executed without changing the model or source. Actual compiled SQL (blank lines normalized):

```sql
SELECT
    reservation_id,
    customer_id,
    room_type,
    booking_date,
    check_in_date,
    check_out_date,
    num_guests,
    nightly_rate,
    total_amount,
    reservation_status,
    booking_channel,
    created_at,
    updated_at,
    loaded_at
FROM SUITES_AT_THE_DATABASE.STAGING.stg_reservations

WHERE updated_at >= (
    SELECT COALESCE(
        DATEADD(DAY, -3, MAX(updated_at)),
        '1900-01-01'::TIMESTAMP_NTZ
    )
    FROM SUITES_AT_THE_DATABASE.MARTS.fct_reservations
)
```

![Compiled SQL comparison](images/incremental_compiled_sql_comparison.png)

| Characteristic | First run | Incremental run |
|---|---|---|
| Target exists | No | Yes |
| is_incremental() | False | True |
| Selected columns | 14 | 14 |
| Filter | None | Target MAX(updated_at) minus 3 days, inclusive |
| Eligible rows at validated baseline | 10,000 | 4,367 |
| Materialization operation | CREATE TABLE (executed) | MERGE (configured, not yet executed) |

The compiled model SQL is a SELECT, not the adapter-generated MERGE. The actual MERGE will be captured in Step 7.

## Schema change behavior

| on_schema_change | Behavior |
|---|---|
| ignore | Does not synchronize target schema with model changes |
| fail | Stops incremental execution when a schema change is detected |
| append_new_columns | Adds new columns without removing existing ones |
| sync_all_columns | Synchronizes added, removed and changed column types where supported |

The chosen `fail` policy requires review of unexpected model-to-target schema changes. None of these settings automatically backfills historical values for added columns. This policy is configured, not deliberately failure-tested in this step.

## Findings and limitations

- First-run and incremental-run compilation demonstrate conditional SQL generation without model changes.
- The initial target is fully reconciled to staging across all 14 columns.
- Late arrivals older than the moving lookback boundary are excluded; a separate backfill or reconciliation strategy would be needed. Source hard deletes are not propagated by this model.
- The MERGE design assumes non-null, unique source keys and reliable source update timestamps. Idempotency and handling of new, changed and late records remain to be demonstrated.
- The first expected assignment finding is satisfied. The full incremental correctness and idempotency rubric criterion remains open until Step 7.
