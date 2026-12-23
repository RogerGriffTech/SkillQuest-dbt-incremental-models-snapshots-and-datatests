# 01 — Environment Configuration

**Project:** Suites at the Database — dbt Incremental Models, Snapshots and Data Quality

## 1. Snowflake infrastructure

| Resource | Configuration |
|---|---|
| Database | `SUITES_AT_THE_DATABASE` |
| Source schema | `RAW` |
| Staging schema | `STAGING` |
| Serving schema | `MARTS` |
| History schema | `SNAPSHOTS` |
| Warehouse | `SATD_WH` |
| Warehouse type | STANDARD |
| Warehouse size | X-Small |
| Auto-suspend | 60 seconds |
| Auto-resume | Enabled |
| Validated warehouse state | SUSPENDED |

The dedicated warehouse and database isolate this project's resources. Automatic suspension reduces idle compute consumption.

## 2. Role-based access

The dedicated `SATD_DBT_ROLE` was created and assigned to the project user and `SYSADMIN`. The following direct grants were validated:

| Privilege | Scope | Count |
|---|---|---:|
| USAGE | Database | 1 |
| USAGE | RAW, STAGING, MARTS, SNAPSHOTS | 4 |
| CREATE TABLE | STAGING, MARTS, SNAPSHOTS | 3 |
| CREATE VIEW | STAGING, MARTS, SNAPSHOTS | 3 |
| USAGE | SATD_WH | 1 |
| **Total** | | **12** |

SELECT access on existing and future RAW tables was configured. Effective source-table access remains to be verified after the source tables are created.

Independent session validation with secondary roles disabled returned:

| CURRENT_ROLE() | CURRENT_WAREHOUSE() | CURRENT_DATABASE() | CURRENT_SCHEMA() |
|---|---|---|---|
| SATD_DBT_ROLE | SATD_WH | SUITES_AT_THE_DATABASE | STAGING |

## 3. Local development environment

| Component | Validated version |
|---|---|
| Python | 3.13.14 |
| pip (virtual environment) | 26.1.2 |
| dbt Core | 1.12.8 |
| dbt Snowflake adapter | 1.12.6 |

A dedicated `.venv` isolates project dependencies. The root `requirements.txt` pins the direct dbt dependencies:

```text
dbt-core==1.12.8
dbt-snowflake==1.12.6
```

Dependency validation using `python -m pip check` returned:

```text
No broken requirements found.
```

## 4. dbt project and connection configuration

The project was initialized with:

```powershell
dbt init suites_at_the_database --skip-profile-setup
```

The existing local dbt profiles file was extended with a separate project profile. The following is a sanitized configuration example, not a credential file:

```yaml
suites_at_the_database:
  target: dev
  outputs:
    dev:
      type: snowflake
      account: YOUR_SNOWFLAKE_ACCOUNT
      user: YOUR_SNOWFLAKE_USERNAME
      authenticator: username_password_mfa
      password: "{{ env_var('DBT_ENV_SECRET_SNOWFLAKE_PASSWORD') }}"
      role: SATD_DBT_ROLE
      database: SUITES_AT_THE_DATABASE
      warehouse: SATD_WH
      schema: STAGING
      threads: 4
```

The password environment variable was confirmed to exist without exposing its value. The local profile and virtual environment are excluded from version control.

## 5. Model organization and schema routing

Default example models were removed. Staging models default to views; marts default to tables, with individual models able to override materialization. Snapshots are configured for the dedicated SNAPSHOTS schema.

| Resource | Configured destination | Default materialization |
|---|---|---|
| Staging | STAGING | View |
| Marts | MARTS | Table |
| Snapshots | SNAPSHOTS | Snapshot |

The `macros/generate_schema_name.sql` override prevents dbt from concatenating the target and custom schema names:

```sql
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
```

This routing approach is intended for an isolated, single-developer project. Shared development environments should preserve developer-specific schema isolation. Actual object placement will be validated when models and snapshots are built.

## 6. Validation evidence

### dbt debug

Selected lines from the successful terminal output (credentials omitted):

```text
14:19:11    profiles.yml file [OK found and valid]
14:19:11    dbt_project.yml file [OK found and valid]
14:19:12    Connection test: [OK connection ok]
14:19:12  All checks passed!
```

### Full project parsing

Command: `dbt parse --no-partial-parse`

Selected terminal output:

```text
14:21:08  Running with dbt=1.12.8
14:21:08  Registered adapter: snowflake=1.12.6
14:21:10  [WARNING]: Configuration paths exist in your dbt_project.yml file which do not apply to any resources.
There are 3 unused configuration paths:
- models.suites_at_the_database.marts
- models.suites_at_the_database.staging
- snapshots.suites_at_the_database
```

These warnings are expected because the configured model and snapshot directories do not yet contain resources.

Manifest validation:

```powershell
Test-Path .\target\manifest.json
```

```text
True
```

## 7. Conclusion

Snowflake connectivity, local dependencies, project configuration and manifest generation have been validated. Source-table access and actual schema routing will be verified during subsequent implementation steps. No models or snapshots have been materialized at this stage.
