# Generic and Singular Data Quality Tests

## 1. Objective

Establish automated data quality controls for Suites at the Database using dbt generic tests and a custom singular business-rule test. Verify that the existing customer and reservation data passes the controls and establish a successful `dbt build` baseline for the subsequent controlled failure and recovery experiment.

The project uses Snowflake with the `SUITES_AT_THE_DATABASE` database, the `SATD_WH` warehouse, dbt Core 1.12.8, dbt-snowflake 1.12.6, the `dev` target, and four execution threads. The results below are from the actual project execution logs.

## 2. Data quality testing architecture

The existing staging models standardize source data from the RAW schema. The reservation incremental fact depends on `stg_reservations`; the customer snapshot depends on `stg_customers`. Data tests are attached to these models through dbt's dependency graph.

![Data quality testing architecture](images/data_quality_testing_architecture.png)

The relationship test links reservation customer IDs to staging customer IDs. Unlike the single-model tests, it has two model dependencies. Its downstream skip behavior must therefore be evaluated according to the dependency graph rather than assumed to apply to every descendant of either parent.

A model-selection check using:

```powershell
dbt ls --select stg_reservations+ --resource-type model --output name
```

returned:

```text
fct_reservations
stg_reservations
```

This confirmed the reservation staging-to-fact dependency before implementing the tests.

## 3. Generic data test implementation

The generic tests are defined in [models/schema.yml](../suites_at_the_database/models/schema.yml).

| Test type | Count | Purpose |
| --- | ---: | --- |
| `not_null` | 10 | Identify missing required values |
| `unique` | 3 | Detect repeated model business keys |
| `accepted_values` | 3 | Restrict status and loyalty fields to permitted categories |
| `relationships` | 1 | Detect reservation customer IDs without a corresponding customer |
| **Total generic tests** | **17** | |

With the additional singular test, the suite contains 18 tests.

![Data quality test type distribution](images/data_quality_test_type_distribution.png)

### Model and column coverage

| Model | Column | Generic tests |
| --- | --- | --- |
| `stg_customers` | `customer_id` | unique, not_null |
| `stg_customers` | `loyalty_tier` | not_null, accepted_values |
| `stg_customers` | `customer_status` | not_null, accepted_values |
| `stg_customers` | `updated_at` | not_null |
| `stg_reservations` | `reservation_id` | unique, not_null |
| `stg_reservations` | `customer_id` | not_null, relationships |
| `stg_reservations` | `reservation_status` | not_null, accepted_values |
| `stg_reservations` | `total_amount` | not_null |
| `stg_reservations` | `updated_at` | not_null |
| `fct_reservations` | `reservation_id` | unique, not_null |

| Model | Generic | Singular | Total |
| --- | ---: | ---: | ---: |
| `stg_customers` | 7 | 0 | 7 |
| `stg_reservations` | 8 | 1 | 9 |
| `fct_reservations` | 2 | 0 | 2 |
| **Total** | **17** | **1** | **18** |

![Data quality model test coverage](images/data_quality_model_test_coverage.png)

### Accepted business values

| Field | Permitted values |
| --- | --- |
| Customer loyalty tier | STANDARD, SILVER, GOLD, PLATINUM |
| Customer status | ACTIVE, INACTIVE |
| Reservation status | CHECKED_OUT, CONFIRMED, CANCELLED, PENDING, CHECKED_IN, NO_SHOW |

The reservation status test is configured with error severity. This provides a single-parent test suitable for the later controlled failure demonstration.

The reservation customer relationship targets `ref('stg_customers')` using the `customer_id` field. Dedicated not-null tests complement the uniqueness, relationship and accepted-values checks; these other tests should not be treated as substitutes for required-value validation.

## 4. Singular business-rule test

The custom test is defined in [tests/assert_positive_reservation_amounts.sql](../suites_at_the_database/tests/assert_positive_reservation_amounts.sql). Its purpose is to identify zero or negative reservation booking amounts.

```sql
-- Identify reservations with non-positive booking amounts
SELECT
    reservation_id,
    customer_id,
    total_amount
FROM {{ ref('stg_reservations') }}
WHERE total_amount <= 0;
```

A dbt data test returns failing rows. In this case, zero returned rows passes the test; a positive failing row count triggers failure at error severity. The separate `not_null` test handles NULL booking amounts, which do not satisfy the comparison predicate.

This is a booking-value validation, not a recognized-revenue rule.

![Singular reservation amount test](images/singular_reservation_amount_test.png)

The singular test passed in 0.99 seconds during the standalone test suite, confirming that there were no matching non-positive booking amounts when the test ran.

## 5. Test registration and discovery

Generic test discovery:

```powershell
dbt ls --resource-type test --select test_type:generic --output name
```

Singular test discovery:

```powershell
dbt ls --resource-type test --select test_type:singular --output name
```

dbt reported three models, one snapshot, 18 data tests, two sources and 569 macros. The generic selection listed 17 tests; the singular selection listed `assert_positive_reservation_amounts`.

| Registration check | Expected | Observed |
| --- | ---: | ---: |
| Generic data tests | 17 | 17 |
| Singular data tests | 1 | 1 |
| Total data tests | 18 | 18 |

Both selections matched the intended test design.

## 6. Standalone data test execution

```powershell
dbt test
```

The standalone command evaluated the existing model relations without rebuilding them.

```text
Finished running 18 data tests in 0 hours 0 minutes and 6.06 seconds (6.06s).

Completed successfully

Done. PASS=18 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=18
```

![Standalone data test execution scorecard](images/data_quality_test_execution_scorecard.png)

| Test category | Passed | Total |
| --- | ---: | ---: |
| Not null | 10 | 10 |
| Unique | 3 | 3 |
| Accepted values | 3 | 3 |
| Relationships | 1 | 1 |
| Singular business rule | 1 | 1 |
| **Total** | **18** | **18** |

All tests passed. No failures, warnings, or skipped tests were reported.

## 7. Successful baseline dbt build

```powershell
dbt build
```

Unlike a standalone `dbt test`, the build runs models, snapshots and tests in dependency order, with independent resources eligible to execute concurrently. A successful baseline is required before deliberately introducing a data quality failure.

```text
Finished running 1 incremental model, 1 snapshot, 18 data tests, 2 view models in 0 hours 0 minutes and 13.75 seconds (13.75s).

Completed successfully

Done. PASS=22 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=22
```

![Baseline dbt build scorecard](images/dbt_baseline_build_scorecard.png)

| Resource | Execution result | Duration |
| --- | --- | ---: |
| STAGING.stg_customers | SUCCESS 1 | 1.60 s |
| STAGING.stg_reservations | SUCCESS 1 | 0.93 s |
| MARTS.fct_reservations | SUCCESS 650 | 3.01 s |
| SNAPSHOTS.snap_customers | SUCCESS 0 | 3.81 s |
| Generic data tests | PASS 17/17 | — |
| Singular business-rule test | PASS 1/1 | — |
| **Entire build** | **PASS 22/22** | **13.75 s** |

The 650 reported by the incremental model is an adapter execution count, not the final fact table row count or evidence of 650 newly inserted records. It is consistent with the previously observed incremental lookback processing scope. The snapshot reported zero changes. No fresh row-count or fingerprint reconciliation was performed for this baseline build.

In the execution log, staging views completed before their dependent tests, the single-parent reservation staging tests passed before the fact model started, and the fact's two key tests passed after its successful execution. Both staging branches were processed concurrently.

The baseline demonstrates successful execution of the dependency graph with valid data. It does not yet prove that an invalid upstream record prevents the downstream fact from running; that is the next experiment.

## 8. Execution performance

![Baseline resource execution performance](images/dbt_baseline_execution_performance.png)

| Command | Resources executed | Duration | Pass rate |
| --- | ---: | ---: | ---: |
| `dbt test` | 18 | 6.06 s | 100% |
| `dbt build` | 22 | 13.75 s | 100% |

### Individual test execution times

All 18 tests passed in both runs.

| Model / test | Standalone (s) | Build (s) |
| --- | ---: | ---: |
| stg_customers — accepted_values customer_status | 1.09 | 0.27 |
| stg_customers — accepted_values loyalty_tier | 1.33 | 0.25 |
| stg_reservations — accepted_values reservation_status | 1.84 | 0.91 |
| assert_positive_reservation_amounts | 0.99 | 0.64 |
| fct_reservations — not_null reservation_id | 0.25 | 0.26 |
| stg_customers — not_null customer_id | 0.68 | 0.24 |
| stg_customers — not_null customer_status | 0.54 | 0.21 |
| stg_customers — not_null loyalty_tier | 0.47 | 0.25 |
| stg_customers — not_null updated_at | 0.22 | 0.20 |
| stg_reservations — not_null customer_id | 0.24 | 0.26 |
| stg_reservations — not_null reservation_id | 0.25 | 0.26 |
| stg_reservations — not_null reservation_status | 0.19 | 0.20 |
| stg_reservations — not_null total_amount | 0.27 | 0.20 |
| stg_reservations — not_null updated_at | 0.24 | 0.21 |
| stg_reservations — relationships customer_id | 0.30 | 0.28 |
| fct_reservations — unique reservation_id | 0.42 | 0.23 |
| stg_customers — unique customer_id | 0.26 | 0.32 |
| stg_reservations — unique reservation_id | 0.19 | 0.23 |

The commands performed different workloads and used concurrent execution. Individual resource durations are not additive measures of the command's wall-clock time. These observed timings are operational evidence, not a controlled performance or warehouse cost benchmark.

## 9. Technical limitations

- Data tests examine the data present when they run; passing tests do not establish that all future data will be valid.
- dbt tests are queries, not database-enforced constraints. A failed test does not automatically roll back an upstream source modification or remove bad data from staging.
- Error-severity data tests can prevent eligible downstream resources from executing in `dbt build`. This behavior depends on the graph and, for multi-parent tests, the downstream dependencies. The failure-propagation experiment has not yet been conducted.
- The suite covers the documented columns and business rule. It is not a comprehensive validation of every field or every snapshot history invariant; the snapshot's historical validity was evaluated separately.
- The results are from the execution logs supplied for this project stage. No additional Snowflake queries were executed during preparation of this document.

## 10. Conclusion

The project now has automated generic and singular data quality coverage across its three dbt models. Discovery confirmed all 18 intended tests, the standalone test suite passed 18 of 18, and the full baseline build passed 22 of 22 resources with no errors, warnings or skipped resources.

The successful baseline establishes the conditions for the next stage: introducing a controlled invalid reservation status, observing the error-severity test and downstream skip, then restoring the source and validating successful recovery.

### References

- [dbt data tests](https://docs.getdbt.com/reference/resource-properties/data-tests)
- [dbt build command](https://docs.getdbt.com/reference/commands/build)
