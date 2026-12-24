# 05 — Incremental processing and idempotency

**Project:** Suites at the Database | **Step:** 7 | **Scope:** incremental inserts, updates, late arrivals, unchanged rerun and final integrity

## 1. Objective

Validate that the incremental reservation fact processes new and modified data correctly, captures delayed records within its three-day lookback, and preserves one logical record per reservation on an unchanged rerun. Reconcile the resulting reservation activity, booking value and booked guest counts against the source.

## 2. Testing strategy

![Incremental processing lifecycle](images/incremental_processing_lifecycle.png)

The tests were executed against the Snowflake model `SUITES_AT_THE_DATABASE.MARTS.FCT_RESERVATIONS` using dbt Core 1.12.8 and dbt-snowflake 1.12.6. The model has a grain of one row per reservation and uses `reservation_id` as its unique key.

| Scenario | Source operation | Expected target behavior |
|---|---|---|
| Initial load | Load 10,000 synthetic reservations | Create the fact table |
| Incremental inserts | Add 500 new reservation IDs | Insert 500 new keys |
| Incremental updates | Modify 100 existing reservations | Update matched keys; no new rows |
| Late-arriving records | Load 50 delayed reservations | Capture all records within the lookback |
| Idempotent rerun | No source changes | Preserve logical table contents |

For each changed batch, the source records were validated before running the model. Target counts, unique keys, business metrics and record-level reconciliation were checked afterward. The unchanged rerun was evaluated separately using a before/after fingerprint and additional integrity checks.

Model: [fct_reservations.sql](../suites_at_the_database/models/marts/fct_reservations.sql)  
Validation script: [validate_incremental_processing.sql](../validations/validate_incremental_processing.sql)  
Initial materialization and compiled SQL: [04 — Incremental model implementation](04_incremental_model_implementation.md)

### Actual incremental implementation

```sql
{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='reservation_id',
        on_schema_change='fail'
    )
}}

-- The incremental predicate in the existing model:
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

The dynamically calculated boundary is inclusive. It uses the maximum source modification timestamp preserved in the existing target, not the current system time or ingestion timestamp. The first run has no incremental predicate because the target does not exist.

The project archive contains the adapter-generated runtime SQL in `suites_at_the_database/target/run/suites_at_the_database/models/marts/fct_reservations.sql`. The following excerpt preserves its MERGE structure while shortening the 14-column update and insert lists for readability:

```sql
MERGE INTO SUITES_AT_THE_DATABASE.MARTS.fct_reservations
    AS DBT_INTERNAL_DEST
USING SUITES_AT_THE_DATABASE.MARTS.fct_reservations__dbt_tmp
    AS DBT_INTERNAL_SOURCE
ON ((DBT_INTERNAL_SOURCE.reservation_id = DBT_INTERNAL_DEST.reservation_id))

WHEN MATCHED THEN UPDATE SET
    "RESERVATION_ID" = DBT_INTERNAL_SOURCE."RESERVATION_ID",
    "CUSTOMER_ID" = DBT_INTERNAL_SOURCE."CUSTOMER_ID"
    -- remaining model columns omitted here

WHEN NOT MATCHED THEN INSERT
    ("RESERVATION_ID", "CUSTOMER_ID" /* remaining columns omitted */)
VALUES
    ("RESERVATION_ID", "CUSTOMER_ID" /* remaining columns omitted */);
```

This is an illustrative excerpt, not a standalone executable statement. The actual generated statement updates/inserts all 14 model columns and is wrapped in a transaction. Matching an eligible existing key updates that row; an eligible new key inserts a row. The matched branch is not restricted to records with newer timestamps, so previously materialized eligible records may be rewritten even when their values are unchanged.

## 3. Initial baseline

The initial model run successfully materialized 10,000 reservations. The previous findings document establishes the first-run table and seven successful manual SQL validations. The source CSV and the final validation script also preserve the following exact baseline metrics.

| Metric | Initial value |
|---|---:|
| Reservation records | 10,000 |
| Unique reservation keys | 10,000 |
| Duplicate reservation keys | 0 |
| Booking value | $16,532,429.18 |
| Booked guests | 25,184 |
| Maximum `UPDATED_AT` | 2026-12-01 00:00:00 |
| Maximum `LOADED_AT` | 2026-12-01 00:00:00 |
| Initial lookback boundary | 2026-11-28 00:00:00 |

The initial full load selected all rows; with the target established, the next incremental selection included 4,367 of the original 10,000 records before any new batch was loaded.

![Target record count progression](images/incremental_target_row_progression.png)

The target grew by exactly 550 rows (5.50%) through inserts and late arrivals. Changes to existing reservations and the unchanged rerun did not increase the row count.

## 4. Incremental inserts

Source script: [insert_new_reservations.sql](../sql/insert_new_reservations.sql).

The source generated 500 previously unused reservation IDs, `R010001` through `R010500`, with deterministic room categories, dates, nightly rates, statuses and timestamps. A `NOT EXISTS` guard prevented inserting a key already present in raw data. The new records qualified relative to the prior target watermark.

After running `dbt run --select fct_reservations`, the target increased from 10,000 to 10,500 rows. The batch contributed $833,775.00 in booking value and 1,250 booked guests.

| Metric | Before | After | Change |
|---|---:|---:|---:|
| Reservations | 10,000 | 10,500 | +500 |
| Booking value | $16,532,429.18 | $17,366,204.18 | +$833,775.00 |
| Booked guests | 25,184 | 26,434 | +1,250 |

The recorded incremental scope was 4,867 eligible source records, including the 500 new keys and 4,367 previously existing keys; 5,633 were excluded. Reprocessing previously eligible keys did not produce duplicate rows.

## 5. Incremental updates

Source script: [update_existing_reservations.sql](../sql/update_existing_reservations.sql).

The source captured the original selected records into a temporary comparison table, modified 100 existing reservations, and validated the expected changes against that baseline. All modifications were applied to original reservation keys from the initial dataset. The three selected groups were distinct.

![Existing reservation update scenarios](images/incremental_reservation_update_scenarios.png)

| Modification | Records | Booking value impact |
|---|---:|---:|
| PENDING → CONFIRMED | 40 | $0.00 |
| CONFIRMED → CANCELLED | 30 | $0.00 |
| STANDARD → DELUXE | 30 | +$18,937.01 |
| **Total** | **100** | **+$18,937.01** |

The room upgrades used a nightly rate of $225.00 and recalculated total amounts from the original stay lengths. Status-only updates did not alter booking value. The source assigned the modified records an `UPDATED_AT` of 2026-12-04 12:00:00 and `LOADED_AT` of 2026-12-05 00:00:00.

The incremental execution processed 4,518 eligible source records. All 100 intended modifications were captured without new target records; target row count remained 10,500. Booking value became $17,385,141.19 and booked guests remained 26,434.

These figures distinguish the **number of business records modified** (100) from the **number of source records eligible for processing** (4,518).

## 6. Late-arriving records

Source script: [insert_late_arriving_reservation.sql](../sql/insert_late_arriving_reservation.sql).

The late-arrival batch contained 50 new reservation IDs, `R010501` through `R010550`. Its source modification timestamps predated the existing target high watermark, while its warehouse arrival timestamp was later.

![Late-arriving data capture](images/incremental_late_arriving_capture.png)

| Timestamp or measure | Value |
|---|---|
| Previous target high watermark | 2026-12-04 12:00:00 |
| Inclusive three-day boundary | 2026-12-01 12:00:00 |
| Earliest batch `UPDATED_AT` | 2026-12-03 08:00:00 |
| Latest batch `UPDATED_AT` | 2026-12-03 08:49:00 |
| Batch `LOADED_AT` | 2026-12-06 00:00:00 |
| Strict watermark eligibility (`updated_at > MAX(updated_at)`) | 0 / 50 |
| Actual lookback capture | 50 / 50 (100%) |
| Booking value captured | $79,600.00 |
| Booked guests added | 125 |

A strict high-watermark filter would have missed this entire batch despite the records being new to the warehouse. The inclusive three-day lookback captured every delayed reservation. The target reached 10,550 rows, $17,464,741.19 in booking value and 26,559 booked guests.

### Watermark progression

![Watermark progression](images/incremental_watermark_progression.png)

The exact initial timestamps come from the initial source CSV. The intermediate timestamps are reconstructed from the deterministic insertion and update SQL and corroborate the timestamp positions in the approved visualization. The recorded final values match the continuation results.

| Stage | Maximum `UPDATED_AT` | Maximum `LOADED_AT` |
|---|---|---|
| Initial load | Dec 1, 00:00 | Dec 1, 00:00 |
| Inserts | Dec 2, 17:19 | Dec 3, 00:00 |
| Updates | Dec 4, 12:00 | Dec 5, 00:00 |
| Late arrivals | Dec 4, 12:00 | Dec 6, 00:00 |
| Idempotent rerun | Dec 4, 12:00 | Dec 6, 00:00 |

All timestamps shown are in December 2026 as stored in Snowflake `TIMESTAMP_NTZ` columns. The late-arriving batch advances the ingestion watermark but does not advance the modification watermark; the latter stays at December 4, 12:00. The two timestamps represent different events and must not be treated as interchangeable.

## 7. Idempotency

After the previous scenarios completed, the incremental model ran again without changing the source data. At that point, 650 source rows qualified under the lookback, all with existing keys.

![Idempotency validation scorecard](images/incremental_idempotency_scorecard.png)

| Metric | Before rerun | After rerun |
|---|---:|---:|
| Target records | 10,550 | 10,550 |
| Unique reservation keys | 10,550 | 10,550 |
| Duplicate keys | 0 | 0 |
| Null reservation keys | 0 | 0 |
| Booking value | $17,464,741.19 | $17,464,741.19 |
| Booked guests | 26,559 | 26,559 |
| Maximum `UPDATED_AT` | Dec 4, 12:00 | Dec 4, 12:00 |
| Maximum `LOADED_AT` | Dec 6, 00:00 | Dec 6, 00:00 |
| Data fingerprint | -350231624964141401 | -350231624964141401 |

The before/after fingerprint was computed with Snowflake `HASH_AGG(*)`. The matching fingerprint complements exact counts, business metric reconciliation and bidirectional `MINUS` checks. A hash match alone is not proof of equality; the combined checks support the result.

The reported six idempotency validation queries passed, with nine summarized checks passing. The source-to-target and target-to-source comparisons reported zero differences. All reservation batches remained present (10,000 initial, 500 incremental inserts and 50 late arrivals), with zero unexpected additions or losses.

The rerun is therefore **logically idempotent** for unchanged input in this tested scenario. It does not imply that no database writes occurred: dbt can issue matched updates even when the payload is unchanged.

## 8. Final data integrity

### Cumulative metric reconciliation

![Cumulative business metric reconciliation](images/incremental_booking_value_reconciliation.png)

| Stage | Reservations | Booking value | Booked guests |
|---|---:|---:|---:|
| Initial load | 10,000 | $16,532,429.18 | 25,184 |
| After inserts | 10,500 | $17,366,204.18 | 26,434 |
| After updates | 10,500 | $17,385,141.19 | 26,434 |
| After late arrivals | 10,550 | $17,464,741.19 | 26,559 |
| After unchanged rerun | 10,550 | $17,464,741.19 | 26,559 |
| **Net change** | **+550** | **+$932,312.01** | **+1,375** |
| **Relative change** | **+5.50%** | **+5.64%** | **+5.46%** |

The expected final values match the arithmetic in the cumulative validation query:

```sql
10000 + 500 + 50                      -- expected rows: 10550
16532429.18 + 833775.00 + 18937.01
    + 79600.00                       -- expected booking value: 17464741.19
25184 + 1250 + 125                    -- expected guests: 26559
```

The reported actual-minus-expected differences were zero for all three metrics.

Booking value is the sum of reservation amounts across all statuses, including cancellations and no-shows; it is not recognized revenue. Likewise, booked guests represent the sum of reservation guest counts, not distinct customers or actual guests who stayed.

### Reservation status reconciliation

![Reservation status distribution comparison](images/incremental_reservation_status_comparison.png)

| Reservation status | Initial | Final | Difference |
|---|---:|---:|---:|
| CHECKED_OUT | 4,000 | 4,000 | 0 |
| CONFIRMED | 3,000 | 3,395 | +395 |
| CANCELLED | 1,500 | 1,585 | +85 |
| PENDING | 800 | 870 | +70 |
| CHECKED_IN | 500 | 500 | 0 |
| NO_SHOW | 200 | 200 | 0 |
| **Total** | **10,000** | **10,550** | **+550** |

New and late-arriving reservations account for the net 550 added keys; changes to existing statuses redistribute records without changing the overall count.

### Final validation results

| Validation | Result |
|---|---|
| Business rule integrity | 0 violations: orphaned reservations, dates, amounts, guest counts, statuses and timestamps |
| Column completeness | 0 rows containing null values across all 14 columns |
| Reservation status distribution | All expected counts matched |
| Cumulative reconciliation | 0 differences in row count, booking value and booked guests |

All four final validation queries passed. These are manual SQL validations from the current experiment, not formal dbt generic or singular tests. Formal tests are implemented in a later assignment step.

## 9. Execution performance

### Logical processing scope

![Incremental processing scope](images/incremental_processing_scope_comparison.png)

| Execution | Source rows | Eligible rows | Eligible share | Excluded rows |
|---|---:|---:|---:|---:|
| Initial load | 10,000 | 10,000 | 100.00% | 0 |
| Inserts | 10,500 | 4,867 | 46.35% | 5,633 |
| Updates | 10,500 | 4,518 | 43.03% | 5,982 |
| Late arrivals | 10,550 | 650 | 6.16% | 9,900 |
| Idempotent rerun | 10,550 | 650 | 6.16% | 9,900 |

Eligibility is based on the logical source selection at each execution, using the target's pre-run watermark for incremental executions. Initial materialization has no incremental filter. The 650 qualifying rows on the final rerun illustrate how the moving boundary limits the logical processing scope while still allowing recent existing keys to be reconsidered.

These counts do not establish Snowflake micro-partition pruning, physical bytes scanned, execution work or compute-credit savings.

### Observed run durations

![Execution performance comparison](images/incremental_execution_performance_comparison.png)

The original dbt log in the supplied project archive (`suites_at_the_database/logs/dbt.log`) records the following exact durations:

| Execution | Model execution | Total dbt execution | Adapter-reported success count |
|---|---:|---:|---:|
| Initial load | 2.09 s | 5.00 s | 10,000 |
| Inserts | 3.67 s | 6.95 s | 500 |
| Updates | 3.36 s | 6.68 s | 4,518 |
| Late arrivals | 3.01 s | 5.72 s | 50 |
| Idempotent rerun | 3.74 s | 7.41 s | 650 |

All five model executions succeeded. The adapter-reported success count is reproduced from the log separately from the pre-run eligible-source count and the business-level records changed; these measures should not be assumed to mean the same thing.

The initial run created the target while subsequent runs executed incremental MERGE operations. Elapsed model and total execution durations reflect the observed runs, not a controlled benchmark. The sample is too small and execution conditions are not controlled for cache, warehouse startup, data distribution or query-plan differences. No runtime or cost saving is claimed.

## 10. Schema change handling

The model sets `on_schema_change='fail'`.

| Configuration | Incremental behavior |
|---|---|
| `ignore` | Does not synchronize the target schema with model changes |
| `fail` | Stops incremental execution when a schema change is detected |
| `append_new_columns` | Adds new columns without removing existing columns |
| `sync_all_columns` | Synchronizes added and removed columns and changed data types where supported |

The chosen `fail` setting prevents unexpected model-to-target schema drift from silently continuing and forces a deliberate decision on the schema change. None of these options automatically backfills historical values for newly added columns. A separate backfill or controlled full refresh may be required when historical data must be populated. This experiment documents the configuration; it did not deliberately exercise a schema change or all four modes.

## 11. Technical limitations

- **Bounded lookback:** a newly arrived or modified row whose `updated_at` precedes the three-day boundary is not selected by the current incremental filter. A separate reconciliation/backfill process is required for older changes. A future-dated or incorrect watermark can also move the boundary forward prematurely.
- **Redundant reprocessing:** recently updated rows remain eligible even if already present. MERGE can physically rewrite matched rows; logical idempotency is not the same as zero DML work.
- **Source hard deletes:** the SELECT and MERGE do not identify or propagate missing source records. Explicit delete handling would be needed if required.
- **Stable keys:** the model assumes unique, non-null reservation IDs. dbt's `unique_key` configuration identifies MERGE matches; it does not independently enforce database uniqueness. Duplicate or null keys can compromise correctness.
- **Reliable modification times:** out-of-order, null or incorrect source timestamps require upstream controls. The model is not a general CDC system or a full history-tracking solution.
- **Evidence scope:** the validation outcomes are recovered results from the completed session. The source CSV, deterministic SQL, final reconciliation constants, actual generated MERGE and dbt log were inspected to substantiate the values. Intermediate timestamps and cumulative metrics were reconstructed from these artifacts; original individual Snowflake result exports were not available. No Snowflake queries were rerun for this documentation.

## 12. Conclusion

The incremental model successfully demonstrated all four post-initial-load scenarios:

- 500 newly inserted reservations captured.
- 100 existing reservations correctly modified with no additional keys.
- 50 late-arriving reservations captured using the three-day lookback.
- An unchanged rerun preserved all 10,550 target rows, with no duplicates or logical data changes.

Final business-rule checks and metric reconciliations reported zero differences or violations. The results satisfy the incremental correctness and idempotency expected finding, including the requested explanation of schema change handling. Customer snapshot history, formal dbt tests and downstream failure protection remain separate assignment milestones.
