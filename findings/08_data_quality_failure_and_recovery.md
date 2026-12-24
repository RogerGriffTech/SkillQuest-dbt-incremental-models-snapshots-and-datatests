# Data Quality Failure Propagation and Recovery

## 1. Objective

Demonstrate that an error-severity dbt data test prevents an affected downstream model from executing when invalid source data enters the Suites at the Database pipeline. Confirm that the existing reservation fact remains unchanged through the failure, restore the synthetic source record, and execute the complete pipeline successfully without disabling any tests.

The experiment uses Snowflake, dbt Core 1.12.8, dbt-snowflake 1.12.6, the `dev` target, and four threads in the `SUITES_AT_THE_DATABASE` database. All reservation data is synthetic. The failure was intentionally introduced in this controlled project environment.

![Controlled failure and recovery lifecycle](images/data_quality_failure_recovery_lifecycle.png)

## 2. Pre-failure pipeline baseline

The previous [generic and singular data quality findings](07_generic_and_singular_data_quality_tests.md) established a successful `dbt build` baseline: three models, one snapshot, and 18 data tests, with all 22 resources passing in 13.75 seconds.

Before modifying any data, read-only Snowflake validations established the following baseline.

| Metric | STAGING.STG_RESERVATIONS | MARTS.FCT_RESERVATIONS |
| --- | ---: | ---: |
| Total reservations | 10,550 | 10,550 |
| Unique reservation keys | 10,550 | 10,550 |
| Null keys | 0 | 0 |
| Duplicate keys | 0 | 0 |
| Total booking value | $17,464,741.19 | $17,464,741.19 |
| Total guests | 26,559 | 26,559 |
| Maximum UPDATED_AT | 2026-12-04 12:00:00 | 2026-12-04 12:00:00 |
| Maximum LOADED_AT | 2026-12-06 00:00:00 | 2026-12-06 00:00:00 |
| Data fingerprint, HASH_AGG(*) | -350231624964141401 | -350231624964141401 |

Bidirectional MINUS reconciliation returned zero source-minus-target and zero target-minus-source records. The existing staging and fact relations therefore matched before the experiment.

### Test reservation selection

| Field | Original value |
| --- | --- |
| RESERVATION_ID | R000003 |
| CUSTOMER_ID | C000212 |
| RAW / STAGING / MARTS status | CONFIRMED |
| Booking value | $2,475.00 |
| UPDATED_AT | 2026-12-04 12:00:00 |
| LOADED_AT | 2026-12-05 00:00:00 |
| Fact-driven lookback boundary | 2026-12-01 12:00:00 |

The candidate was selected from reservations that already existed in the raw, staging and fact layers and satisfied the current incremental lookback condition.

## 3. Controlled data quality violation

The reservation status accepted-values test in [models/schema.yml](../suites_at_the_database/models/schema.yml) permits:

- CHECKED_OUT
- CONFIRMED
- CANCELLED
- PENDING
- CHECKED_IN
- NO_SHOW

It has error severity. A non-null, non-permitted status is therefore suitable for producing a single, isolated data quality failure without violating the other tests.

The recovery script, [restore_reservation_data_quality_failure.sql](../sql/restore_reservation_data_quality_failure.sql), was prepared before the source mutation. The controlled injection script, [inject_reservation_data_quality_failure.sql](../sql/inject_reservation_data_quality_failure.sql), was then executed as SYSADMIN.

```sql
-- Introduce an invalid reservation status for controlled failure testing
UPDATE RAW.RAW_RESERVATIONS
SET RESERVATION_STATUS = 'INVALID_STATUS'
WHERE RESERVATION_ID = 'R000003'
    AND CUSTOMER_ID = 'C000212'
    AND RESERVATION_STATUS = 'CONFIRMED'
    AND TOTAL_AMOUNT = 2475.00
    AND UPDATED_AT = '2026-12-04 12:00:00'::TIMESTAMP_NTZ
    AND LOADED_AT = '2026-12-05 00:00:00'::TIMESTAMP_NTZ
    AND (
        SELECT COUNT(*)
        FROM RAW.RAW_RESERVATIONS
        WHERE RESERVATION_ID = 'R000003'
    ) = 1;
```

The update reported one row updated and zero multi-joined rows updated. Only the reservation status was modified, deliberately leaving source and ingestion timestamps unchanged because the candidate was already eligible for incremental processing.

### Validation after injection

| Data layer | Reservation ID | Reservation status | Booking value |
| --- | --- | --- | ---: |
| RAW | R000003 | INVALID_STATUS | $2,475.00 |
| STAGING | R000003 | INVALID_STATUS | $2,475.00 |
| MARTS | R000003 | CONFIRMED | $2,475.00 |

| Metric | STAGING | MARTS |
| --- | ---: | ---: |
| Total reservations | 10,550 | 10,550 |
| Unique reservation keys | 10,550 | 10,550 |
| Invalid statuses | 1 | 0 |
| Booking value | $17,464,741.19 | $17,464,741.19 |
| Total guests | 26,559 | 26,559 |
| Data fingerprint | -4843199658700140111 | -350231624964141401 |

The staging view reflected the raw source mutation immediately. The materialized reservation fact still contained the previously validated status. The changed staging fingerprint and unchanged fact fingerprint provided the pre-failure reference points.

![Reservation status progression across data layers](images/data_quality_reservation_status_progression.png)

## 4. Incremental processing eligibility

The [incremental reservation model](../suites_at_the_database/models/marts/fct_reservations.sql) uses the target's maximum UPDATED_AT minus three days as its inclusive lookback boundary:

```sql
WHERE updated_at >= (
    SELECT COALESCE(
        DATEADD(DAY, -3, MAX(updated_at)),
        '1900-01-01'::TIMESTAMP_NTZ
    )
    FROM {{ this }}
)
```

After injection, the eligibility validation returned:

| Reservation ID | Status | UPDATED_AT | High watermark | Lookback boundary | Eligibility |
| --- | --- | --- | --- | --- | --- |
| R000003 | INVALID_STATUS | 2026-12-04 12:00:00 | 2026-12-04 12:00:00 | 2026-12-01 12:00:00 | ELIGIBLE |

![Invalid record incremental eligibility](images/data_quality_invalid_record_eligibility.png)

Because its UPDATED_AT falls inside the lookback, the invalid reservation meets the incremental model's source filtering condition. The subsequent protection cannot be attributed to the record being outside the processing window.

## 5. Intentional dbt build failure

With the invalid source record still present, the complete pipeline was executed:

```powershell
dbt build
```

dbt discovered three models, one snapshot, 18 data tests, two sources and 569 macros. The essential observed log lines were:

```text
2 of 22 OK created sql view model STAGING.stg_reservations [SUCCESS 1 in 0.68s]
3 of 22 FAIL 1 accepted_values_stg_reservations_reservation_status__CHECKED_OUT__CONFIRMED__CANCELLED__PENDING__CHECKED_IN__NO_SHOW [FAIL 1 in 0.75s]
19 of 22 SKIP relation MARTS.fct_reservations [SKIP]
21 of 22 SKIP test unique_fct_reservations_reservation_id [SKIP]
20 of 22 SKIP test not_null_fct_reservations_reservation_id [SKIP]
22 of 22 OK snapshotted SNAPSHOTS.snap_customers [SUCCESS 0 in 4.84s]

Finished running 1 incremental model, 1 snapshot, 18 data tests, 2 view models in 0 hours 0 minutes and 14.21 seconds (14.21s).

Completed with 1 error, 0 partial successes, and 0 warnings:

[ERROR]: in test accepted_values_stg_reservations_reservation_status__CHECKED_OUT__CONFIRMED__CANCELLED__PENDING__CHECKED_IN__NO_SHOW (models\schema.yml)
  Got 1 result, configured to fail if != 0

Done. PASS=18 WARN=0 ERROR=1 SKIP=3 NO-OP=0 REUSED=0 TOTAL=22
```

The log excerpt retains the observed results and resource names; unrelated passed test lines and timestamp prefixes are omitted for readability.

### Resource execution outcomes

| Resource | Observed result | Duration |
| --- | --- | ---: |
| STAGING.stg_customers | SUCCESS | 0.83 s |
| STAGING.stg_reservations | SUCCESS | 0.68 s |
| Reservation status accepted-values test | FAIL 1 | 0.75 s |
| Remaining reservation staging tests (including singular and relationships) | PASS 8/8 | — |
| Customer staging tests | PASS 7/7 | — |
| MARTS.fct_reservations | SKIP | Not executed |
| Fact unique and not-null tests | SKIP 2/2 | Not executed |
| SNAPSHOTS.snap_customers | SUCCESS 0 | 4.84 s |
| Entire dbt build | PASS=18, ERROR=1, SKIP=3 | 14.21 s |

The accepted-values test returned one failing result. The pre-failure staging validation independently confirmed exactly one invalid reservation row; the generic test's reported failing result is not assumed to be a row count for every possible accepted-values test configuration.

![dbt build failure propagation](images/dbt_build_failure_propagation.png)

This is the intended failure behavior. The upstream data test failed, the reservation fact model and its dependent tests were skipped, and the independent customer staging and snapshot resources completed successfully. The remaining reservation staging tests, including the positive booking-amount test and relationship test, also passed, demonstrating that the error was isolated to the selected status rule.

## 6. Downstream model protection

After the failed build and before restoring the source, the fact table was evaluated again.

| Metric | Before failure | After failed build |
| --- | ---: | ---: |
| Total rows | 10,550 | 10,550 |
| Unique reservation keys | 10,550 | 10,550 |
| Duplicate keys | 0 | 0 |
| Null keys | 0 | 0 |
| Invalid statuses | 0 | 0 |
| Booking value | $17,464,741.19 | $17,464,741.19 |
| Total guests | 26,559 | 26,559 |
| Maximum UPDATED_AT | 2026-12-04 12:00:00 | 2026-12-04 12:00:00 |
| Maximum LOADED_AT | 2026-12-06 00:00:00 | 2026-12-06 00:00:00 |
| Data fingerprint | -350231624964141401 | -350231624964141401 |

The exact observed bidirectional differences were:

| Comparison | Reservation ID | Status | Booking value | UPDATED_AT | LOADED_AT |
| --- | --- | --- | ---: | --- | --- |
| SOURCE_MINUS_TARGET | R000003 | INVALID_STATUS | $2,475.00 | 2026-12-04 12:00:00 | 2026-12-05 00:00:00 |
| TARGET_MINUS_SOURCE | R000003 | CONFIRMED | $2,475.00 | 2026-12-04 12:00:00 | 2026-12-05 00:00:00 |

The fact table fingerprint, counts, keys, booking value, guests and timestamps all matched the baseline. The two differences were the two versions of the same intentionally modified reservation, one in each MINUS direction. Thus, the execution log and database validation together demonstrate that the invalid record did not reach the downstream fact.

## 7. Source data restoration

After downstream protection was verified, the prepared recovery script was executed as SYSADMIN.

```sql
-- Restore the original reservation status
UPDATE RAW.RAW_RESERVATIONS
SET RESERVATION_STATUS = 'CONFIRMED'
WHERE RESERVATION_ID = 'R000003'
    AND CUSTOMER_ID = 'C000212'
    AND RESERVATION_STATUS = 'INVALID_STATUS'
    AND TOTAL_AMOUNT = 2475.00
    AND UPDATED_AT = '2026-12-04 12:00:00'::TIMESTAMP_NTZ
    AND LOADED_AT = '2026-12-05 00:00:00'::TIMESTAMP_NTZ
    AND (
        SELECT COUNT(*)
        FROM RAW.RAW_RESERVATIONS
        WHERE RESERVATION_ID = 'R000003'
    ) = 1;
```

The update reported one row updated and zero multi-joined rows updated.

The subsequent read-only staging validation returned:

| Metric | Restored staging value |
| --- | ---: |
| Total rows | 10,550 |
| Unique reservation keys | 10,550 |
| Invalid status count | 0 |
| Booking value | $17,464,741.19 |
| Total guests | 26,559 |
| Data fingerprint | -350231624964141401 |

The restored staging fingerprint matched its pre-failure value. Along with the successful guarded update and validation results, this established readiness for a full recovery build using the existing model and tests.

## 8. Successful recovery build

After source repair, the user reran the complete command without clearing the fact table, altering tests, disabling any test, or using a full refresh:

```powershell
dbt build
```

The essential observed log lines were:

```text
3 of 22 PASS accepted_values_stg_reservations_reservation_status__CHECKED_OUT__CONFIRMED__CANCELLED__PENDING__CHECKED_IN__NO_SHOW [PASS in 1.07s]
19 of 22 OK created sql incremental model MARTS.fct_reservations [SUCCESS 650 in 2.77s]
21 of 22 PASS not_null_fct_reservations_reservation_id [PASS in 0.22s]
22 of 22 PASS unique_fct_reservations_reservation_id [PASS in 0.27s]
20 of 22 OK snapshotted SNAPSHOTS.snap_customers [SUCCESS 0 in 3.85s]

Finished running 1 incremental model, 1 snapshot, 18 data tests, 2 view models in 0 hours 0 minutes and 12.86 seconds (12.86s).

Completed successfully

Done. PASS=22 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=22
```

The 650 reported by the adapter is the model execution count, consistent with the earlier 650-row lookback processing scope. It does not imply 650 newly inserted reservations. The final row-count and reconciliation checks below establish the actual logical outcome.

### Build execution comparison

| Metric | Baseline | Intentional failure | Recovery |
| --- | ---: | ---: | ---: |
| Resources passed | 22 | 18 | 22 |
| Errors | 0 | 1 | 0 |
| Skipped | 0 | 3 | 0 |
| Warnings | 0 | 0 | 0 |
| Total resources | 22 | 22 | 22 |
| Total duration | 13.75 s | 14.21 s | 12.86 s |
| Incremental fact model | SUCCESS | SKIP | SUCCESS |

![Build outcome comparison](images/dbt_build_outcome_comparison.png)

| Resource | Baseline | Intentional failure | Recovery |
| --- | ---: | ---: | ---: |
| Customer staging view | 1.60 s | 0.83 s | 0.85 s |
| Reservation staging view | 0.93 s | 0.68 s | 0.71 s |
| Incremental reservation fact | 3.01 s | Skipped | 2.77 s |
| Customer snapshot | 3.81 s | 4.84 s | 3.85 s |
| Reservation status accepted-values test | 0.91 s | 0.75 s (FAIL) | 1.07 s (PASS) |

![Execution performance comparison](images/dbt_failure_recovery_execution_performance.png)

These durations are observed operational evidence, not a controlled performance or cost benchmark. The workloads differed and independent resources executed concurrently.

## 9. Final data integrity reconciliation

The successful recovery build was followed by full final integrity validation using [validate_data_quality_failure.sql](../validations/validate_data_quality_failure.sql).

| Metric | Final STAGING | Final MARTS |
| --- | ---: | ---: |
| Total reservations | 10,550 | 10,550 |
| Unique reservation keys | 10,550 | 10,550 |
| Duplicate keys | 0 | 0 |
| Null keys | 0 | 0 |
| Invalid statuses | 0 | 0 |
| Booking value | $17,464,741.19 | $17,464,741.19 |
| Total guests | 26,559 | 26,559 |
| Maximum UPDATED_AT | 2026-12-04 12:00:00 | 2026-12-04 12:00:00 |
| Maximum LOADED_AT | 2026-12-06 00:00:00 | 2026-12-06 00:00:00 |
| Data fingerprint | -350231624964141401 | -350231624964141401 |

![Data fingerprint preservation throughout failure and recovery](images/data_quality_fingerprint_preservation.png)

| Final reconciliation | Different records |
| --- | ---: |
| SOURCE_MINUS_TARGET | 0 |
| TARGET_MINUS_SOURCE | 0 |

### Restored reservation state

| Layer | Reservation ID | Status | Booking value | UPDATED_AT | LOADED_AT |
| --- | --- | --- | ---: | --- | --- |
| RAW | R000003 | CONFIRMED | $2,475.00 | 2026-12-04 12:00:00 | 2026-12-05 00:00:00 |
| STAGING | R000003 | CONFIRMED | $2,475.00 | 2026-12-04 12:00:00 | 2026-12-05 00:00:00 |
| MARTS | R000003 | CONFIRMED | $2,475.00 | 2026-12-04 12:00:00 | 2026-12-05 00:00:00 |

### Manual validation summary

| Experiment stage | Queries | Passed expected checks |
| --- | ---: | ---: |
| Pre-failure baseline and candidate | 3 | 3 |
| Post-injection state and eligibility | 3 | 3 |
| Post-failure downstream protection | 2 | 2 |
| Source restoration | 1 | 1 |
| Final recovery validation | 3 | 3 |
| **Total** | **12** | **12** |

In addition to these manual read-only queries, both guarded source updates reported exactly one row updated and zero multi-joined rows updated. The two experimental dbt builds produced the intended failure and subsequent success.

![Final recovery validation scorecard](images/data_quality_recovery_scorecard.png)

## 10. Technical findings and limitations

- **Data quality gate:** An error-severity generic accepted-values test attached to the staging reservation model prevented its dependent incremental fact model from running in the observed dbt build.
- **Selective failure propagation:** The customer staging tests and independent customer snapshot completed despite the reservation failure. The relationship test has two model parents; its observed success does not imply that every multi-parent test gates every descendant of either parent.
- **Protection rather than rollback:** RAW and STAGING contained the invalid status during the failed build. dbt did not automatically undo the raw change or roll back the staging view. The existing materialized downstream fact remained intact because its execution was skipped. Explicit source correction was still necessary.
- **Correctness evidence:** Matching HASH_AGG(*) values corroborate data preservation; a hash alone is not an absolute proof of equality. The bidirectional MINUS checks, equal row/key counts, zero duplicate or null keys, and the restored candidate state provide additional evidence.
- **Controlled test conditions:** The experiment changed only a status on a synthetic record known to lie within the three-day lookback. This isolates the rule under test; it is not a generic claim about production change data capture or every possible late-arriving update.
- **Execution scope:** Successful recovery was demonstrated using dbt build, not dbt run alone. In other execution paths, such as an unguarded model run, the same upstream test gate may not be evaluated.
- **Reporting semantics:** Booking value includes all reservation statuses; it is not recognized revenue.
- **Evidence sources:** The document records the user's actual Snowflake query results and dbt execution logs. No additional Snowflake queries were performed while preparing the findings. Partial log excerpts are used for readability.

## 11. Conclusion

The controlled experiment successfully demonstrated the assignment's failure-propagation requirement:

1. A clean baseline contained 10,550 unique reservations.
2. One deliberately modified reservation failed the accepted-values test and met the incremental processing filter.
3. The full dbt build reported one error and three skipped resources, including the downstream reservation fact.
4. The fact's original fingerprint, operational metrics and valid reservation status were preserved.
5. The source record was explicitly restored and the recovery build passed all 22 resources.
6. Final staging-to-fact reconciliation returned zero differences and both relations matched the original data fingerprint.

The observed results establish how the configured dbt build dependency gate protects the affected downstream model from invalid source data while allowing independent resources to complete and permitting a controlled source correction and successful recovery.

### References

- [dbt build command](https://docs.getdbt.com/reference/commands/build)
- [dbt data tests](https://docs.getdbt.com/reference/resource-properties/data-tests)
