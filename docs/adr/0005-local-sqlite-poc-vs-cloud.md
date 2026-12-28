# ADR 0005 — Local sqlite3 PoC versus cloud target

- Status: Accepted
- Date: 2026-12-28
- Deciders: Data Architecture
- Related: `docs/01_discovery.md`, `docs/04_to_be_architecture.md`, `dbt_project/models/gold/schema_gold_ddl.sql`

## Context

The target platform is a cloud Medallion estate on Azure, with portable contracts for Snowflake or Databricks. The local workstation has limited free disk. A full cloud sandbox, Databricks runtime, or extra analytical engines would consume space and budget before the contracts are proven.

The PoC still has to demonstrate Bronze evidence, Silver DQ, Gold star schema, PII split, and lineage columns. Discovery volume is small enough for a single-file analytical database.

## Decision

Implement the local PoC with Python and built-in `sqlite3`.

- sqlite3 emulates Silver, Gold, restricted, and quarantine tables.
- `data/raw/` remains the Bronze landing for the synthetic extracts.
- Gold grains, business keys, and audit columns follow `schema_gold_ddl.sql`. sqlite types may differ (`TEXT` / `REAL` / `INTEGER`); names and grains do not.
- Cloud target remains Azure EU storage + scheduled compute, with Snowflake or Databricks as optional query engines later.
- Migration changes engine, storage path, and IAM. It does not change the published data contract.

## Consequences

- PoC runs without extra packages or a cloud subscription.
- sqlite3 has limited concurrency, no native schema RBAC, and weaker warehouse features. Those controls are documented in the To-Be IAM matrix and implemented at cloud cutover.
- DECIMAL precision and timestamp types need a compatibility check when moving to DuckDB, Snowflake, or Databricks.
- GDPR / lineage: PoC uses synthetic PII only; restricted tables still isolate name, email, and phone. Audit columns are mandatory in sqlite so cloud lineage does not start from zero.
- FinOps: local PoC cost is near zero; cloud spend starts only after contracts are stable.

## Alternatives Considered

| Alternative | Why not chosen |
| --- | --- |
| DuckDB as the PoC engine | Closer to the Gold DDL dialect, but the package install failed on this workstation for lack of disk space. sqlite3 is already available in Python. |
| Cloud-only PoC on Azure / Snowflake / Databricks | Proves IAM and scale earlier, but spends budget and setup time before DQ and star-schema contracts are stable. |
| CSV files only, no SQL engine | Cannot demonstrate star joins, SCD tables, or auditor queries. |
| PostgreSQL locally | Stronger SQL, extra install and disk. Unnecessary for a single-user PoC. |
