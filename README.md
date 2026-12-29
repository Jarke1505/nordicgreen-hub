# NordicGreen Hub

ESG / CSRD energy and carbon reporting platform for a Finnish commercial property manager.

**Status:** Portfolio case — local PoC verified  
**Domain:** 15 buildings in Helsinki, Espoo, and Vantaa  
**Working language:** English

---

## Executive Summary

NordicGreen Hub turns fragmented operational data into building-level energy, cost, waste, and carbon figures that operations can act on, finance can reconcile, and sustainability can use for CSRD disclosure.

The current estate cannot support that outcome. Hourly Helen / Fortum feeds arrive with gaps and anomalies. ERP utility invoices are booked to legal entities, not buildings. Building-manager spreadsheets mix waste figures with tenant contact data. FMI temperature is usable for heating normalisation only after city-name and date cleanup.

The target platform is a governed batch data product with three binding constraints:

- **GDPR** — tenant name, email, and phone stay in a restricted zone; reporting marts keep a token and masking status.
- **Auditability** — every published KPI carries source system, batch identity, ingest time, and transformation version, so a CSRD figure can be walked back to Bronze.
- **FinOps** — batch processing, EU residency, and a cloud run-rate target of **≤ €400 / month**. Hourly files do not justify a 24/7 streaming estate.

---

## Architecture Overview

The design follows Medallion integration (Bronze → Silver → Gold) and a Kimball star schema in Gold.

| Document | Purpose |
| --- | --- |
| [`docs/01_discovery.md`](docs/01_discovery.md) | Business goal, stakeholders, KPIs, NFRs, GDPR, MVP scope |
| [`docs/02_as_is_audit.md`](docs/02_as_is_audit.md) | Source inventory and profiling of the dirty extracts |
| [`docs/03_data_model.md`](docs/03_data_model.md) | Glossary, ER model, DQ rules, grain and SCD |
| [`docs/04_to_be_architecture.md`](docs/04_to_be_architecture.md) | Target platform, security, FinOps, PoC mapping |
| [`docs/05_poc_runbook.md`](docs/05_poc_runbook.md) | How to run and verify the local pipeline |
| [`docs/review/proof_pack.md`](docs/review/proof_pack.md) | Review proof pack: lineage, quarantine funnel, DQ catalog, demo track |

Architecture decisions:

| ADR | Decision |
| --- | --- |
| [`docs/adr/0001-medallion-architecture.md`](docs/adr/0001-medallion-architecture.md) | Medallion instead of direct ETL |
| [`docs/adr/0002-legal-entity-building-allocation.md`](docs/adr/0002-legal-entity-building-allocation.md) | Legal entity → building allocation bridge |
| [`docs/adr/0003-pii-tokenization.md`](docs/adr/0003-pii-tokenization.md) | Tenant contact tokenization |
| [`docs/adr/0004-kimball-star-schema-gold.md`](docs/adr/0004-kimball-star-schema-gold.md) | Star schema in Gold |
| [`docs/adr/0005-local-sqlite-poc-vs-cloud.md`](docs/adr/0005-local-sqlite-poc-vs-cloud.md) | sqlite3 PoC with portable contracts |

Cloud target: Azure in an EU region, with table contracts portable to Snowflake or Databricks. The local PoC proves those contracts on Python and `sqlite3`.

---

## Local PoC Results

The PoC loads the synthetic extracts in `data/raw/`, builds Bronze / Silver / Gold, and writes `data/poc/nordicgreen.db`.

Verified behaviour:

- Medallion layers on `sqlite3` + Python standard library
- Deterministic PII tokenization; Gold stores `contact_token` only
- IoT quarantine for negative readings, spikes, missing values, and duplicate meter-hours
- Invoice allocation from legal entity to building, with reconciliation inside the 1% discovery KPI
- Idempotent reload of the same `batch_id`
- DQ suite covering schema, ranges, uniqueness, lineage, and PII column absence

Latest verified run (`batch_id=poc-6b5ccc46613c3e39`):

| Layer | Result |
| --- | --- |
| Bronze | 65,384 source rows landed across four extracts |
| Silver | 63,173 energy hours, 30 invoices, 169 waste events, 269 city-days |
| Quarantine | 1,719 rejected or superseded rows |
| Gold | Star schema plus CSRD, reconciliation, and completeness views |
| DQ | 11 / 11 checks passed |

The warehouse file is a local artefact and is excluded from version control.

---

## Quick Start

Prerequisites: Python 3. No extra packages are required.

```powershell
py -3 scripts\run_poc.py
```

Optional:

```powershell
$env:NORDICGREEN_PII_SALT = "replace-with-local-secret"
py -3 scripts\run_poc.py --batch-id poc-manual-001
```

The pipeline prints table counts, DQ results, and database size. Detailed checks are in [`docs/05_poc_runbook.md`](docs/05_poc_runbook.md).

To regenerate the synthetic sources:

```powershell
py -3 scripts\generate_dirty_data.py
py -3 scripts\profile_data.py
```

---

## Repository Layout

```text
docs/                 Discovery, audit, model, architecture, ADRs, runbook
data/raw/             Synthetic dirty source extracts
scripts/              Generators, profiler, and PoC pipeline
dbt_project/          Gold DDL contract for the target warehouse
```
