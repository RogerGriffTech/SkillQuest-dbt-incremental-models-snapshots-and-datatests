# dbt Incremental Models, Snapshots and Data Quality

## Learning objective

Build models that process only new data correctly, keep history of changing records, and fail fast on bad data.

## Expected findings

1. An incremental model with unique_key and an is_incremental() filter with a lookback window; show the compiled SQL of a first run and an incremental run.
2. Proof that rerunning does not create duplicates (row counts before and after), and a short explanation of on_schema_change.
3. A snapshot of a customers table (timestamp strategy). Change one record in the source, rerun, and show both versions with dbt_valid_from and dbt_valid_to.
4. schema.yml tests: unique, not_null, accepted_values and relationships, plus one singular test in tests/ for a business rule (for example no negative amounts).
5. dbt build output showing a test failing on purpose and the downstream model being skipped.

## Grading rubric · up to 30 XP

| Criteria | XP |
|---|---:|
| Incremental model correct and idempotent | 8 |
| Snapshot history demonstrated | 6 |
| Generic and singular tests | 6 |
| Explains how dbt build protects downstream models | 5 |
| Clear evidence (outputs and screenshots) | 5 |
| **Total** | **30** |

---

## Business Scenario

### Suites at the Database

**Industry:** Hospitality  
**Business domain:** Hotel reservations and customer management

Suites at the Database is a fictional hotel that manages customer information, room reservations, booking modifications, cancellations and loyalty memberships through its property management system.

As reservation activity increases, rebuilding the entire analytical dataset whenever a reservation is created or modified becomes increasingly inefficient. The hotel also needs to preserve historical customer information and ensure that invalid reservation records do not affect downstream management reports.

### Project Purpose

This project aims to implement a Snowflake-based analytics pipeline using dbt to efficiently process new and modified reservations, maintain historical customer records and enforce data quality throughout the transformation process.

### Business Objectives

- Reduce unnecessary data processing through incremental transformations.
- Capture new, modified and late-arriving reservation records.
- Prevent duplicate reservations during repeated pipeline executions.
- Maintain historical customer information and loyalty membership changes.
- Prevent invalid data from affecting downstream reporting.
- Provide reliable reservation activity and booking value metrics.

### Data Sources

| Dataset | Description | Planned initial volume |
|---|---|---:|
| Customers | Customer information, contact details, loyalty memberships and account statuses. | 1,000 |
| Reservations | Reservation details, room categories, stay dates, booking amounts and reservation statuses. | 10,000 |

All datasets will be synthetically generated for educational purposes and will not contain real customer information.

### Business Use Cases

| Use case | Description |
|---|---|
| New reservations | Process newly created hotel reservations. |
| Reservation modifications | Update existing reservations without creating duplicate records. |
| Late-arriving reservations | Capture delayed records using an incremental lookback window. |
| Customer loyalty changes | Preserve historical customer membership levels using snapshots. |
| Data quality enforcement | Identify invalid reservations and prevent affected downstream models from executing. |
| Reservation reporting | Provide reliable analytical data for hotel management. |
