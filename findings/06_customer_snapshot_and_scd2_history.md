# 06 — Customer snapshot and SCD Type 2 history

**Project:** Suites at the Database | **Step:** 8 | **Scope:** timestamp-strategy dbt snapshot, historical change tracking, idempotency and temporal integrity

## 1. Objective

Preserve historical customer information as customer profiles change. The experiment demonstrates that a timestamp-strategy dbt snapshot retains an existing SILVER loyalty membership as a historical version when a customer is upgraded to GOLD, creates a current version with the new membership, and does not create additional versions on an unchanged rerun.

This complements the reservation fact's incremental MERGE strategy: the reservation fact retains one logical row per reservation, whereas the customer snapshot intentionally retains one row per observed version of a customer.

## 2. Snapshot architecture

![Customer snapshot architecture](images/customer_snapshot_architecture.png)

The customer staging view normalizes the 12 source columns and casts the source timestamps to Snowflake `TIMESTAMP_NTZ`. The existing `dbt_project.yml` routes snapshot resources into the SNAPSHOTS schema. The project already grants the dbt role usage and object creation privileges in that schema.

| Layer | Relation | Final record count |
|---|---|---:|
| RAW | `SUITES_AT_THE_DATABASE.RAW.RAW_CUSTOMERS` | 1,000 |
| STAGING | `SUITES_AT_THE_DATABASE.STAGING.STG_CUSTOMERS` | 1,000 |
| SNAPSHOTS | `SUITES_AT_THE_DATABASE.SNAPSHOTS.SNAP_CUSTOMERS` | 1,001 |

The additional snapshot row represents historical storage, not a duplicate customer in the source or an additional customer.

Environment: dbt Core 1.12.8, dbt-snowflake 1.12.6, target `dev`, four threads, warehouse `SATD_WH`. The source update was performed using the existing source-authoring role `SYSADMIN`; dbt snapshot execution used the project's configured `SATD_DBT_ROLE`.

## 3. Source readiness

Prior to implementation, the current staging view was validated. The snapshot's business key and timestamp strategy require stable, unique, non-null customer IDs and trustworthy modification timestamps.

| Validation | Observed result |
|---|---:|
| Source customer records | 1,000 |
| Unique customer IDs | 1,000 |
| Duplicate keys | 0 |
| Invalid keys (null or blank) | 0 |
| Null modification timestamps | 0 |
| Invalid timestamp sequences or null required timestamps | 0 |
| Existing SNAP_CUSTOMERS relations | 0 |

| Watermark | Initial observed value |
|---|---|
| Minimum UPDATED_AT | 2022-04-12 08:05:23.000 |
| Maximum UPDATED_AT | 2026-11-29 09:18:45.000 |

Initial loyalty distribution:

| Loyalty tier | Customers |
|---|---:|
| STANDARD | 600 |
| SILVER | 250 |
| GOLD | 100 |
| PLATINUM | 50 |
| **Total** | **1,000** |

Five active SILVER customers were returned as potential upgrade candidates: C000001, C000008, C000014, C000015 and C000017. Customer C000001 was selected for the experiment. Its original `UPDATED_AT` was 2026-07-11 10:29:34.000 and `LOADED_AT` was 2026-12-01 00:00:00.000.

## 4. Snapshot implementation

Snapshot configuration: [snap_customers.yml](../suites_at_the_database/snapshots/snap_customers.yml).

```yaml
snapshots:
  - name: snap_customers
    relation: ref('stg_customers')
    config:
      unique_key: customer_id
      strategy: timestamp
      updated_at: updated_at
```

| Setting | Purpose |
|---|---|
| `relation` | Uses the normalized customer staging view |
| `unique_key` | Identifies the same business customer across versions |
| `strategy: timestamp` | Detects a newer source modification timestamp for a customer |
| `updated_at` | Provides the source change timestamp used for version tracking |
| `schema: SNAPSHOTS` (inherited) | Routes the materialized snapshot into the snapshot schema |

The configuration uses YAML-based snapshot declarations supported by the installed dbt Core version. No schema overrides were required because the existing project config sets the snapshot schema. The project macro for schema naming uses the configured custom schema name directly.

Snapshot discovery was checked with:

```powershell
dbt ls --select snap_customers --resource-type snapshot --output json
```

The first discovery attempt found no snapshot because the YAML file had not been saved. Once saved, dbt reported three models, one snapshot, two sources and 569 macros. The returned resource configuration confirmed that the snapshot was enabled, materialized as snapshot, used schema SNAPSHOTS, timestamp strategy, customer_id as the unique key and updated_at as the change timestamp. Its dependency was `model.suites_at_the_database.stg_customers`. The earlier unused snapshot configuration warning disappeared. This was a resolved file-discovery issue, not a failed snapshot execution.

For reference: [dbt snapshot configurations](https://docs.getdbt.com/reference/snapshot-configs).

## 5. Initial execution

Command: `dbt snapshot --select snap_customers`.

The first snapshot execution succeeded, with dbt reporting 1,000 records in 2.57 seconds and a total dbt duration of 6.32 seconds. The run summary reported PASS=1, WARN=0, ERROR=0 and SKIP=0.

### Materialized structure

The snapshot preserved the 12 business columns and added four metadata columns. Snowflake reported all 16 columns as nullable; the actual values were validated independently rather than assuming physical NOT NULL constraints.

| Position | Column | Data type | Nullable |
|---:|---|---|---|
| 1 | CUSTOMER_ID | TEXT | YES |
| 2 | FIRST_NAME | TEXT | YES |
| 3 | LAST_NAME | TEXT | YES |
| 4 | EMAIL | TEXT | YES |
| 5 | CITY | TEXT | YES |
| 6 | STATE | TEXT | YES |
| 7 | COUNTRY | TEXT | YES |
| 8 | LOYALTY_TIER | TEXT | YES |
| 9 | CUSTOMER_STATUS | TEXT | YES |
| 10 | CREATED_AT | TIMESTAMP_NTZ | YES |
| 11 | UPDATED_AT | TIMESTAMP_NTZ | YES |
| 12 | LOADED_AT | TIMESTAMP_NTZ | YES |
| 13 | DBT_SCD_ID | TEXT | YES |
| 14 | DBT_UPDATED_AT | TIMESTAMP_NTZ | YES |
| 15 | DBT_VALID_FROM | TIMESTAMP_NTZ | YES |
| 16 | DBT_VALID_TO | TIMESTAMP_NTZ | YES |

| Metadata column | Role in the experiment |
|---|---|
| `DBT_SCD_ID` | Surrogate identifier for a customer version |
| `DBT_UPDATED_AT` | Modification timestamp recorded by the snapshot |
| `DBT_VALID_FROM` | Inclusive beginning of the version's validity period |
| `DBT_VALID_TO` | End of a historical version's validity period; NULL for a current version |

For timestamp-strategy snapshots in this experiment, the `DBT_UPDATED_AT` and `DBT_VALID_FROM` values match the source UPDATED_AT on each captured version. They represent reported source change times, not necessarily the time at which a snapshot first observed a record.

### Initial validations

| Validation | Observed result |
|---|---:|
| Total snapshot records | 1,000 |
| Unique customers | 1,000 |
| Unique version IDs | 1,000 |
| Current records | 1,000 |
| Historical records | 0 |
| Invalid metadata | 0 |
| Timestamp mismatches | 0 |
| SOURCE_MINUS_SNAPSHOT | 0 |
| SNAPSHOT_MINUS_SOURCE | 0 |

The bidirectional reconciliation compared all 12 business columns, excluding snapshot metadata. Combined with equal customer counts and unique keys, zero differences confirmed complete initial source-to-current-snapshot equality.

![Snapshot version progression](images/customer_snapshot_version_progression.png)

## 6. Customer modification

Source script: [update_customer_loyalty.sql](../sql/update_customer_loyalty.sql).

A controlled source update upgraded the active customer C000001 from SILVER to GOLD. The timestamp values below were selected as synthetic business-event and warehouse-arrival times consistent with the experiment's chronology; no real customer records are involved.

```sql
UPDATE RAW.RAW_CUSTOMERS
SET
    LOYALTY_TIER = 'GOLD',
    UPDATED_AT = '2026-12-07 09:00:00'::TIMESTAMP_NTZ,
    LOADED_AT = '2026-12-07 12:00:00'::TIMESTAMP_NTZ
WHERE CUSTOMER_ID = 'C000001'
    AND LOYALTY_TIER = 'SILVER'
    AND CUSTOMER_STATUS = 'ACTIVE'
    AND UPDATED_AT = '2026-07-11 10:29:34'::TIMESTAMP_NTZ;
```

The guarded update reported one row updated. Other business fields were not included in the update. RAW and STAGING immediately showed the GOLD membership, with UPDATED_AT 2026-12-07 09:00:00.000 and LOADED_AT 2026-12-07 12:00:00.000. Before the next snapshot execution the snapshot still contained the original SILVER membership, with its original timestamps.

![Customer change propagation](images/customer_snapshot_change_propagation.png)

| Data layer | Loyalty tier after source modification, before snapshot execution | Status |
|---|---|---|
| RAW | GOLD | ACTIVE |
| STAGING | GOLD | ACTIVE |
| SNAPSHOTS | SILVER | ACTIVE |

The snapshot remains unchanged until a subsequent snapshot execution tracks the new source version. The staging view reflects its source directly.

![Customer loyalty distribution comparison](images/customer_loyalty_upgrade_distribution.png)

| Loyalty tier | Initial source count | After update | Change |
|---|---:|---:|---:|
| STANDARD | 600 | 600 | 0 |
| SILVER | 250 | 249 | -1 |
| GOLD | 100 | 101 | +1 |
| PLATINUM | 50 | 50 | 0 |
| **Total** | **1,000** | **1,000** | **0** |

The loyalty counts represent current source customers, not the full historical snapshot table. An upgrade redistributes one customer across two tiers without increasing the total customer population.

## 7. SCD Type 2 history

The second `dbt snapshot --select snap_customers` executed successfully. dbt reported a success count of 1 in 5.76 seconds, with a total duration of 10.06 seconds. The target contained 1,001 records and 1,000 unique business customer keys afterward.

![SCD Type 2 customer history](images/customer_scd2_history_timeline.png)

The actual customer history returned by the validation query is reproduced below. All timestamps are Snowflake TIMESTAMP_NTZ values displayed in the experiment's synthetic chronology.

| Field | Historical version | Current version |
|---|---|---|
| CUSTOMER_ID | C000001 | C000001 |
| LOYALTY_TIER | SILVER | GOLD |
| CUSTOMER_STATUS | ACTIVE | ACTIVE |
| UPDATED_AT | 2026-07-11 10:29:34.000 | 2026-12-07 09:00:00.000 |
| LOADED_AT | 2026-12-01 00:00:00.000 | 2026-12-07 12:00:00.000 |
| DBT_SCD_ID | 9cc4aa1b59a14c0314f1ef35140f179b | 12d788db2553e9a981f7e1d966a0d10e |
| DBT_UPDATED_AT | 2026-07-11 10:29:34.000 | 2026-12-07 09:00:00.000 |
| DBT_VALID_FROM | 2026-07-11 10:29:34.000 | 2026-12-07 09:00:00.000 |
| DBT_VALID_TO | 2026-12-07 09:00:00.000 | NULL |
| RECORD_VERSION | HISTORICAL | CURRENT |

The original SILVER version retained its original SCD ID. The GOLD version received a distinct SCD ID. The historical version's DBT_VALID_TO equals the current version's DBT_VALID_FROM, establishing an exact boundary without a gap or overlap. The valid-to timestamp is treated as an exclusive upper bound when querying history at a point in time.

The observed population after the second snapshot was:

| Metric | Initial execution | After source modification and second snapshot |
|---|---:|---:|
| Customer versions | 1,000 | 1,001 |
| Unique customers | 1,000 | 1,000 |
| Unique version IDs | 1,000 | 1,001 |
| Current versions | 1,000 | 1,000 |
| Historical versions | 0 | 1 |
| Customers with history | 0 | 1 |
| Missing current versions | 0 | 0 |
| Multiple current versions | 0 | 0 |

All four historical version validations passed. Because the business key can repeat across historical versions, uniqueness is assessed for the version identifier and for the current business key, not for CUSTOMER_ID across the complete snapshot.

## 8. Idempotency

The source was left unchanged after the second snapshot. Before the third execution, the complete staging relation and snapshot relation were independently fingerprinted using Snowflake `HASH_AGG(*)`. The same queries were repeated afterward.

The third snapshot execution reported SUCCESS 0 in 4.33 seconds and completed in 8.48 seconds total. There were no warnings, errors or skipped resources.

![Snapshot idempotency scorecard](images/customer_snapshot_idempotency_scorecard.png)

| Metric | Before rerun | After rerun |
|---|---:|---:|
| Snapshot records | 1,001 | 1,001 |
| Unique customers | 1,000 | 1,000 |
| Unique version IDs | 1,001 | 1,001 |
| Current versions | 1,000 | 1,000 |
| Historical versions | 1 | 1 |
| Snapshot fingerprint | 7747417703350402153 | 7747417703350402153 |
| Source customers | 1,000 | 1,000 |
| Source unique customers | 1,000 | 1,000 |
| Source UPDATED_AT maximum | 2026-12-07 09:00:00.000 | 2026-12-07 09:00:00.000 |
| Source LOADED_AT maximum | 2026-12-07 12:00:00.000 | 2026-12-07 12:00:00.000 |
| Source fingerprint | -4044412127821915030 | -4044412127821915030 |

Matching fingerprints, counts and unique version IDs provide complementary evidence that the logical contents of the input and snapshot were unchanged. A matching non-cryptographic hash alone is not a guarantee of exact equality, so the final bidirectional reconciliation and temporal-integrity checks were also performed.

The unchanged rerun did not create a third version of C000001, an additional record for another customer or a changed validity interval. This establishes logical idempotency for the tested unchanged-input case; it does not imply that dbt or the warehouse performed no work.

## 9. Final data integrity

Validation script: [validate_customer_snapshot.sql](../validations/validate_customer_snapshot.sql).

![Final snapshot integrity scorecard](images/customer_snapshot_integrity_scorecard.png)

The final source-to-snapshot comparison selected the current snapshot versions (DBT_VALID_TO IS NULL) and compared all 12 business columns in both directions using MINUS. The validation also used LEAD ordered by DBT_VALID_FROM and DBT_SCD_ID within each customer ID to check adjacent version intervals.

| Validation | Observed result |
|---|---:|
| Snapshot total records | 1,001 |
| Invalid snapshot metadata | 0 |
| Non-unique or null version IDs | 0 |
| Invalid validity periods | 0 |
| Validity gaps | 0 |
| Overlapping versions | 0 |
| Customers with a closed latest version | 0 |
| Timestamp mismatches | 0 |
| SOURCE_MINUS_SNAPSHOT | 0 |
| SNAPSHOT_MINUS_SOURCE | 0 |
| Customers with multiple current versions | 0 |
| Customers missing a current version | 0 |

The last two measures were directly verified after the second snapshot; the unchanged rerun's matching snapshot fingerprint and counts support their continued validity. All current-version counts reconciled to the 1,000 source customers.

Twenty manual SQL validation queries were successfully completed across source readiness, initial snapshot records, source modification, historical version tracking, pre-rerun baseline and post-rerun validation. Snapshot registration was also verified separately after correcting the unsaved YAML file. These checks are manually executed evidence; they are not a claim that formal dbt generic or singular tests have already been implemented.

## 10. Execution performance

![Snapshot execution performance](images/customer_snapshot_execution_performance.png)

The observed dbt console outputs recorded the following durations and adapter-reported success counts:

| Execution | Reported count | Snapshot execution | Total dbt execution |
|---|---:|---:|---:|
| Initial snapshot | 1,000 | 2.57 s | 6.32 s |
| Customer modification | 1 | 5.76 s | 10.06 s |
| Unchanged rerun | 0 | 4.33 s | 8.48 s |

All three executions reported PASS=1, WARN=0, ERROR=0, SKIP=0, NO-OP=0 and REUSED=0. The adapter-reported count is not the snapshot table row count or a complete measure of physical DML work. A snapshot update can close one historical row and insert a new row while reporting one changed record.

These are observed execution times for three different scenarios, not a controlled performance benchmark. The data volume, warehouse startup, cache, implementation path and other execution conditions can influence measured times. No performance or cost savings are claimed.

## 11. Technical limitations

- **Timestamp reliability:** the timestamp strategy relies on a stable, meaningful UPDATED_AT that advances when business attributes change. An unchanged, null, incorrect or out-of-order timestamp can prevent a changed record from being detected correctly.
- **Snapshot frequency:** snapshots capture versions observed at execution time. Multiple intermediate source changes occurring between runs may not all be recorded. Snapshotting an existing source does not reconstruct earlier versions that were never observed.
- **Business keys:** customer_id must remain stable, non-null and unique in the current source. The configured unique_key is a matching rule, not an enforcement mechanism for Snowflake uniqueness.
- **Validity dates versus observation:** the timestamp strategy records source modification timestamps as validity starts. For the initial captured version, this may be earlier than the date at which the snapshot first observed that source record.
- **Hard deletes:** source record deletion was not tested; no hard-delete tracking configuration was explicitly added. A policy for representing deleted customers would require separate consideration and validation.
- **Historical storage:** snapshot record counts can exceed the active customer population. Reporting that requires only current customer attributes should use DBT_VALID_TO IS NULL; point-in-time reporting requires appropriate validity filters.
- **Evidence scope:** all execution times, fingerprints, timestamps and SQL validation results in this document come from the observed project session and the results shared by the user. No new live Snowflake queries were run during documentation.

## 12. Conclusion

The snapshot experiment demonstrated timestamp-based SCD Type 2 change tracking and met the assignment's expected customer-history finding:

- 1,000 customer records were initially materialized as current versions.
- The SILVER-to-GOLD customer upgrade created one additional historical version without increasing the customer population.
- The historical record closed exactly when the current version began, with distinct version identifiers and no invalid intervals.
- The unchanged rerun reported zero newly changed records; source and snapshot fingerprints remained identical.
- The final snapshot contained 1,001 versions, 1,000 unique customers, 1,000 current versions and one historical version, with zero recorded data-integrity violations.

The next assignment milestone is implementing formal dbt data tests (generic and singular) before demonstrating intentional failure propagation and recovery.
