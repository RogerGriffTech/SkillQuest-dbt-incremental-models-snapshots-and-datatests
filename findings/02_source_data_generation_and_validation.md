# 02 — Source Data Generation and Validation

## Suites at the Database

### Objective
Establish a reproducible, validated source baseline for incremental reservation models, customer snapshots and dbt data quality tests.

## Source design

Both tables reside in `SUITES_AT_THE_DATABASE.RAW`. Customers have one current row per customer; reservations have one current row per reservation. Business keys are CUSTOMER_ID and RESERVATION_ID respectively. Reservations reference customers through CUSTOMER_ID. RAW columns are nullable and keys are logical, allowing later intentional data quality failures.

| Table | Columns and types |
|---|---|
| RAW_CUSTOMERS | CUSTOMER_ID VARCHAR(20); FIRST_NAME, LAST_NAME, CITY, STATE, COUNTRY VARCHAR(100); EMAIL VARCHAR(255); LOYALTY_TIER, CUSTOMER_STATUS VARCHAR(20); CREATED_AT, UPDATED_AT, LOADED_AT TIMESTAMP_NTZ |
| RAW_RESERVATIONS | RESERVATION_ID, CUSTOMER_ID VARCHAR(20); ROOM_TYPE, BOOKING_CHANNEL VARCHAR(30); BOOKING_DATE, CHECK_IN_DATE, CHECK_OUT_DATE DATE; NUM_GUESTS INTEGER; NIGHTLY_RATE NUMBER(10,2); TOTAL_AMOUNT NUMBER(12,2); RESERVATION_STATUS VARCHAR(20); CREATED_AT, UPDATED_AT, LOADED_AT TIMESTAMP_NTZ |

DDL: [create_raw_tables.sql](../sql/create_raw_tables.sql). Structure and permission checks: [validate_raw_tables.sql](../validations/validate_raw_tables.sql).

## Synthetic generation

![Source pipeline](images/source_data_pipeline.png)

The [Python generator](../src/generate_source_data.py) uses standard-library CSV, random, datetime, Decimal and pathlib. Seed 42 and a fixed simulated cutoff of 2026-12-01 00:00:00 make initial generation reproducible. Customer IDs use C000001 format; reservations use R000001 format. Emails use example.com. Loyalty tiers and reservation statuses use exact shuffled counts; room types, booking channels and customer statuses use weighted sampling. Reservation amounts represent booked value, not recognized revenue. LOADED_AT is simulated, not the actual upload timestamp.

| File | Generated rows | Bytes |
|---|---:|---:|
| raw_customers.csv | 1,000 | 144,726 |
| raw_reservations.csv | 10,000 | 1,623,404 |

Files are generated under `data/initial/` and excluded from Git. Python syntax validation returned exit code 0; generation completed successfully.

## Local validation evidence

The independent [validation script](../validations/validate_source_data.py) returned the following results.

![Local scorecard](images/local_data_quality_scorecard.png)

| Check | Result | Observed evidence |
|---|---|---|
| Customer column definitions | PASS | Expected headers |
| Customer record count | PASS | 1,000 |
| Unique customer IDs | PASS | 0 duplicates |
| Unique customer emails | PASS | 0 duplicates |
| No missing customer values | PASS | 0 |
| Exact loyalty tier distribution | PASS | Exact match |
| Valid customer statuses | PASS | 0 invalid |
| Synthetic email domain | PASS | 0 invalid |
| Customer timestamp consistency | PASS | 0 invalid |
| Reservation column definitions | PASS | Expected headers |
| Reservation record count | PASS | 10,000 |
| Unique reservation IDs | PASS | 0 duplicates |
| No missing reservation values | PASS | 0 |
| Customer referential integrity | PASS | 0 orphans |
| Exact reservation status distribution | PASS | Exact match |
| Valid room types | PASS | 0 invalid |
| Valid booking channels | PASS | 0 invalid |
| Reservation date consistency | PASS | 0 invalid |
| Reservation financial calculations | PASS | 0 invalid |
| Room category pricing | PASS | 0 invalid |
| Valid guest counts | PASS | 0 invalid |
| Reservation status and date consistency | PASS | 0 invalid |
| Reservation timestamp consistency | PASS | 0 invalid |

```text
Total checks: 23
Passed:       23
Failed:       0
Success rate: 100.00%
Source data validation PASSED.
Exit code: 0
```

## Ingestion and reconciliation

CSV files were uploaded to existing RAW tables using Snowsight. Before and after SQL counts were supplied; original upload screenshots were not captured. No reload was performed for evidence purposes.

| Table | Before | After | Local count | Difference |
|---|---:|---:|---:|---:|
| RAW_CUSTOMERS | 0 | 1,000 | 1,000 | 0 |
| RAW_RESERVATIONS | 0 | 10,000 | 10,000 | 0 |

![Row reconciliation](images/source_row_count_reconciliation.png)

## Snowflake validation evidence

Queries in [validate_loaded_data.sql](../validations/validate_loaded_data.sql) were run using the planned SATD_DBT_ROLE session configuration. Eight result sets were returned.

| Table | Total rows | Unique IDs | Duplicate IDs | Null IDs | Rows with nulls |
|---|---:|---:|---:|---:|---:|
| RAW_CUSTOMERS | 1,000 | 1,000 | 0 | 0 | 0 |
| RAW_RESERVATIONS | 10,000 | 10,000 | 0 | 0 | 0 |

Orphaned reservations: 0.

| Reservation business rule | Invalid rows |
|---|---:|
| Dates | 0 |
| Amounts | 0 |
| Guest counts | 0 |
| Room pricing | 0 |

| Table | Invalid timestamp order | Invalid simulated load timestamp |
|---|---:|---:|
| RAW_CUSTOMERS | 0 | 0 |
| RAW_RESERVATIONS | 0 | 0 |

### Reconciled distributions

| Loyalty tier | Local | Snowflake | Percentage |
|---|---:|---:|---:|
| STANDARD | 600 | 600 | 60.00% |
| SILVER | 250 | 250 | 25.00% |
| GOLD | 100 | 100 | 10.00% |
| PLATINUM | 50 | 50 | 5.00% |

![Loyalty tiers](images/customer_loyalty_distribution.png)

| Reservation status | Local | Snowflake | Percentage |
|---|---:|---:|---:|
| CHECKED_OUT | 4,000 | 4,000 | 40.00% |
| CONFIRMED | 3,000 | 3,000 | 30.00% |
| CANCELLED | 1,500 | 1,500 | 15.00% |
| PENDING | 800 | 800 | 8.00% |
| CHECKED_IN | 500 | 500 | 5.00% |
| NO_SHOW | 200 | 200 | 2.00% |

![Reservation statuses](images/reservation_status_distribution.png)

### Additional local distributions

These distributions were measured locally; they were not separately reconciled in Snowflake.

| Room type | Count | Actual | Expected |
|---|---:|---:|---:|
| STANDARD | 4,961 | 49.61% | 50% |
| DELUXE | 3,028 | 30.28% | 30% |
| EXECUTIVE_SUITE | 1,538 | 15.38% | 15% |
| PRESIDENTIAL_SUITE | 473 | 4.73% | 5% |

![Room types](images/room_type_distribution.png)

| Booking channel | Count | Percentage |
|---|---:|---:|
| DIRECT_WEBSITE | 4,043 | 40.43% |
| ONLINE_TRAVEL_AGENCY | 3,019 | 30.19% |
| PHONE | 1,417 | 14.17% |
| TRAVEL_AGENCY | 1,030 | 10.30% |
| WALK_IN | 491 | 4.91% |

![Booking channels](images/booking_channel_distribution.png)

| Customer status | Count | Percentage |
|---|---:|---:|
| ACTIVE | 895 | 89.50% |
| INACTIVE | 105 | 10.50% |

![Customer status](images/customer_status_distribution.png)

## Timestamp boundaries and incremental baseline

| Metric | RAW_CUSTOMERS | RAW_RESERVATIONS |
|---|---|---|
| MIN(CREATED_AT) | 2022-01-02 01:12:01 | 2025-08-30 05:42:45 |
| MAX(CREATED_AT) | 2024-12-31 09:23:23 | 2026-11-30 23:59:52 |
| MIN(UPDATED_AT) | 2022-04-12 08:05:23 | 2025-12-09 16:59:31 |
| MAX(UPDATED_AT) | 2026-11-29 09:18:45 | 2026-12-01 00:00:00 |
| MAX(LOADED_AT) | 2026-12-01 00:00:00 | 2026-12-01 00:00:00 |

![Initial incremental watermark](images/initial_incremental_watermark.png)

The initial reservation source maximum UPDATED_AT is 2026-12-01 00:00:00. Subtracting three days gives 2026-11-28 00:00:00. The planned incremental model will derive its moving boundary from the target maximum, not a hard-coded source timestamp. Initial full-load target equality and incremental behavior remain to be demonstrated.

## Conclusion and limitations

All 23 implemented local checks passed; Snowflake counts, selected distributions and business rules matched expectations. This establishes a baseline for dbt development, not proof of exact row-by-row equality or exhaustive data quality. The local validator assumes parseable dates and numbers. Original upload screenshots are unavailable; before/after SQL counts provide ingestion evidence. No incremental, snapshot or dbt test behavior is claimed as completed here.
