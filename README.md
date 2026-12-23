# Learning objective

Build models that process only new data correctly, keep history of changing records, and fail fast on bad data.

## Expected findings

1. An incremental model with unique_key and an is_incremental() filter with a lookback window; show the compiled SQL of a first run and an incremental run.
2. Proof that rerunning does not create duplicates (row counts before and after), and a short explanation of on_schema_change.
3. A snapshot of a customers table (timestamp strategy). Change one record in the source, rerun, and show both versions with dbt_valid_from and dbt_valid_to.
4. schema.yml tests: unique, not_null, accepted_values and relationships, plus one singular test in tests/ for a business rule (for example no negative amounts).
5. dbt build output showing a test failing on purpose and the downstream model being skipped.

## Grading rubric · up to 30 XP

| Criterion | XP |
|---|---:|
| Incremental model correct and idempotent | 8 |
| Snapshot history demonstrated | 6 |
| Generic and singular tests | 6 |
| Explains how dbt build protects downstream models | 5 |
| Clear evidence (outputs and screenshots) | 5 |
| **Total** | **30** |
