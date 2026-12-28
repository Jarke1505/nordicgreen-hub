# NordicGreen Hub — Local PoC Runbook

**Document status:** Implementation guide  
**Date:** 2026-12-28  
**Related:** `docs/04_to_be_architecture.md`, `docs/adr/0005-local-sqlite-poc-vs-cloud.md`

The PoC runs on Python 3 and built-in `sqlite3`. It loads the synthetic extracts in `data/raw/`, builds Bronze / Silver / Gold, and writes one database file.

## Prerequisites

- Python 3 with the standard library only
- Source files already present in `data/raw/`:
  - `energy_iot_logs.json`
  - `erp_utility_invoices.csv`
  - `waste_and_tenants_manual.csv`
  - `fmi_weather_daily.csv`

Optional: set a non-default token key before a shared demo.

```powershell
$env:NORDICGREEN_PII_SALT = "replace-with-local-secret"
```

If the variable is unset, the pipeline uses a documented PoC default and prints a warning.

## Run

From the repository root:

```powershell
py -3 scripts\run_poc.py
```

Optional arguments:

```powershell
py -3 scripts\run_poc.py --batch-id poc-manual-001
py -3 scripts\run_poc.py --db-path data\poc\nordicgreen.db
```

Default `batch_id` is derived from the SHA-256 checksums of the four source files. Re-running the same sources reuses the same `batch_id`.

## Idempotency

At the start of a run the pipeline deletes Bronze, Silver, restricted, Gold, and DQ rows for that `batch_id`, then reloads. A second run does not duplicate facts or dimensions. `etl_audit_log` keeps the history of each run.

## What the pipeline does

1. **Bronze** — land source-grain rows with `_source_system`, `_batch_id`, `_ingested_at`, `_checksum`. `bronze_waste_manual` is restricted landing and still contains synthetic PII.
2. **Silver** — parse dates and decimals, resolve building and city aliases, quarantine invalid rows, deduplicate, tokenize contacts.
3. **Gold** — publish the star schema and CSRD views. Direct identifiers stay in `restricted_tenant_contact_identity`.
4. **DQ** — schema, not-null, range, uniqueness, allocation, reconciliation, and PII-column checks.

## Artefacts

| Path | Purpose |
| --- | --- |
| `data/poc/nordicgreen.db` | SQLite warehouse |
| `bronze_*` | Source landing and `bronze_ingest_manifest` |
| `silver_*` | Conformed surviving rows and `silver_quarantine` |
| `restricted_tenant_contact_identity` | Token map with synthetic name, email, phone |
| `gold_dim_*`, `gold_fact_*`, `gold_bridge_*` | Star schema |
| `gold_vw_csrd_building_month` | Building-month ESG metrics |
| `gold_vw_invoice_reconciliation` | Legal-entity allocation control totals |
| `gold_vw_energy_completeness` | Observed vs expected meter-hours |
| `etl_audit_log` | Step status, row counts, duration, errors |
| `dq_check_result` | Latest DQ outcomes for the batch |

## Check DQ and counters

```powershell
py -3 -c "import sqlite3; c=sqlite3.connect(r'data/poc/nordicgreen.db'); print(*c.execute('select step_name, status, rows_in, rows_out, rows_quarantine, duration_ms from etl_audit_log order by run_id desc limit 8'), sep='\n'); print('---'); print(*c.execute('select check_name, status, actual from dq_check_result order by check_run_id'), sep='\n')"
```

Useful SQL:

```sql
SELECT reason_code, COUNT(*) FROM silver_quarantine GROUP BY reason_code;
SELECT * FROM gold_vw_csrd_building_month LIMIT 20;
SELECT * FROM gold_vw_invoice_reconciliation;
SELECT COUNT(*) FROM gold_dim_tenant_contact_sanitized;
```

Gold tables must not contain `contact_full_name`, `contact_email`, or `contact_phone`.

## Reset

Delete `data/poc/nordicgreen.db` and run the pipeline again. Source files in `data/raw/` stay unchanged.
