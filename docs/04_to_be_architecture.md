# NordicGreen Hub — To-Be Architecture

**Document status:** Baseline for implementation  
**Date:** 2026-12-28  
**Classification:** Internal / portfolio case  
**Owner:** Data Architecture  
**Related:** `docs/01_discovery.md`, `docs/02_as_is_audit.md`, `docs/03_data_model.md`  
**Decisions:** `docs/adr/0001-medallion-architecture.md`, `docs/adr/0002-legal-entity-building-allocation.md`, `docs/adr/0003-pii-tokenization.md`, `docs/adr/0004-kimball-star-schema-gold.md`, `docs/adr/0005-local-sqlite-poc-vs-cloud.md`

ADR 0001 and ADR 0004 replace the earlier combined Medallion + star-schema draft. ADR 0002 and ADR 0003 remain the allocation and PII decisions.

---

## Platform Concept

NordicGreen Hub is a batch analytical platform for building-level energy, cost, waste, and carbon reporting. The target estate runs in an EU Azure region. Table contracts stay portable to Snowflake or Databricks if the portfolio or consumer pattern later justifies that move (ADR 0005).

The platform uses Medallion layers (ADR 0001):

| Layer | Purpose | Contents |
| --- | --- | --- |
| Bronze | Immutable evidence | Source payloads, file/API identity, `_batch_id`, `_ingested_at`. Includes restricted PII files. |
| Silver | Conformed operations | Parsed types, canonical keys, surviving rows, quarantine, PII split, DQ flags. |
| Gold | Reporting | Kimball star schema from `docs/03_data_model.md` and `dbt_project/models/gold/schema_gold_ddl.sql` (ADR 0004). |

Processing is scheduled batch. Hourly IoT lands as files and is curated within the 4-hour freshness target. Monthly close publishes Gold by business day 5. Streaming is out of MVP scope: current volume is under 1 million IoT rows per year, and the FinOps cap is €400 / month.

Canonical keys that sources do not provide are governed reference data: building master, `bridge_entity_building_allocation`, city aliases, and building-name aliases.

---

## Data Flow

```mermaid
flowchart LR
    subgraph Sources["Sources"]
        IOT["Helen / Fortum / IoT JSON"]
        ERP["ERP invoice CSV/XML"]
        XLS["Building-manager Excel"]
        FMI["FMI API"]
        REF["Reference data<br/>building master, allocation,<br/>aliases, emission factors"]
    end

    subgraph Bronze["Bronze — EU landing"]
        RAW["Object storage<br/>immutable batches"]
        PIIRAW["Restricted PII landing"]
    end

    subgraph Silver["Silver — conform"]
        PARSE["Parse, type, canonical keys"]
        DQ["DQ gates and quarantine"]
        TOKEN["PII tokenize"]
        SURV["Surviving records"]
    end

    subgraph Gold["Gold — star schema"]
        DIM["Dimensions and bridges"]
        FACT["Facts: energy, invoices,<br/>waste, weather"]
        KPI["CSRD / finance / ops marts"]
    end

    subgraph Serve["Consumers"]
        BI["BI dashboards"]
        AUD["Auditor lineage pack"]
        FIN["Finance reconciliation"]
    end

    IOT --> RAW
    ERP --> RAW
    FMI --> RAW
    REF --> RAW
    XLS --> PIIRAW
    RAW --> PARSE
    PIIRAW --> PARSE
    PARSE --> DQ --> SURV
    PARSE --> TOKEN
    SURV --> DIM
    SURV --> FACT
    TOKEN --> DIM
    DIM --> KPI
    FACT --> KPI
    KPI --> BI
    KPI --> FIN
    KPI --> AUD
    RAW --> AUD
```

Control flow for each batch:

1. Land source extract in Bronze with `_source_system`, `_batch_id`, `_ingested_at`.
2. Run Silver rules from `docs/03_data_model.md` (dedup, negatives, aliases, allocation, HDD, PII).
3. Publish Gold only from surviving Silver rows and current reference versions.
4. Write a publication record for monthly CSRD figures. A restatement creates a new batch; the previous publication remains readable.

---

## Security, Governance & GDPR

### Encryption and residency

- Persistent data, backups, logs, and secrets stay in the EU/EEA. Preferred region: Finland or another EU Azure region.
- TLS in transit. Encryption at rest on object storage, warehouse, and secret store.
- Source credentials for Helen, Fortum, ERP, and FMI live in a managed secret store.

### RBAC

| Role | Bronze | Restricted PII | Silver | Gold |
| --- | --- | --- | --- | --- |
| Data platform | Read / write | No standing access | Read / write | Read / write |
| Data steward | Read | Read / write | Read | Read |
| Property operations | No | Read for approved cases | Read operational views | Read |
| Finance | No | No | No | Invoice and allocation facts |
| Sustainability / auditor | Evidence extract | No | DQ and lineage | Published KPIs and lineage |
| BI consumer | No | No | No | Read marts |

Human access uses named accounts and MFA. Pipeline identities are least-privilege.

### PII from the As-Is audit

The waste and tenant file carried `contact_full_name`, `contact_email`, and `contact_phone` on every profiled row. Target handling follows ADR 0003:

- Excel originals land only in the restricted Bronze zone.
- Silver writes direct identifiers to `restricted.tenant_contact_identity`.
- Gold `dim_tenant_contact_sanitized` stores `contact_token` and `pii_masking_status`.
- `manager_comment` is treated as potentially identifying and stays out of Gold.
- Development and the local PoC use the synthetic contacts already present in `data/raw/`. Production PII is not copied to PoC or development.
- Restricted PII retention: lease duration + 24 months, then anonymise.

### Lineage and audit logs

Every curated and Gold row carries `_source_system`, `_batch_id`, and `_ingested_at`. Facts also carry `_transformation_version`. Reference versions travel with the measure: emission factor, floor area, allocation key, FMI station.

Audit logs record pipeline runs, quarantine counts, Gold publications, restatements, and access to the restricted zone. Retention of pipeline and access logs: 24 months. CSRD evidence retention: 7 years for curated facts, invoice extracts, and Excel originals.

An auditor request is answered from Gold publication + Silver DQ outcome + Bronze batch identity, without opening the restricted PII map unless the request is an approved operational case.

---

## FinOps

Discovery cap: **≤ €400 / month** for compute, storage, and orchestration in an EU region.

| Lever | Target design |
| --- | --- |
| Compute | Scheduled jobs and auto-suspend warehouses. No 24/7 cluster for hourly files. |
| Storage | Bronze as Parquet/JSON on object storage. Hot Silver/Gold for 24 months of operations; older Bronze to cool/archive tiers. 7-year CSRD evidence stays retrievable. |
| Orchestration | A few daily and monthly pipelines. FMI once per day. ERP and Excel on close cadence. |
| Query | BI reads Gold stars and monthly aggregates. Hourly facts are queried for operations windows, not full-history scans by default. |
| Environments | One production estate. PoC and development stay local or on a small non-prod footprint. |
| Tags | `environment`, `domain` (`energy`, `finance`, `waste`, `weather`), `owner`. |

Cost control rules:

- Partition Bronze and Silver IoT by ingest date.
- Compact small JSON batches to Parquet after landing.
- Keep emission factors, allocation bridges, and aliases as small reference tables.
- Any design that would exceed €400 / month requires a new ADR with a quantified alternative.

Snowflake or Databricks remain compatible engines. They are not the MVP default if an always-on warehouse would breach the cap. Azure serverless or auto-suspend SQL is the first cloud fit for this volume.

---

## Local PoC Mapping (`sqlite3` + Python)

The PoC proves contracts, DQ rules, lineage columns, and the Gold star. It does not reproduce cloud IAM or multi-user scale. sqlite3 is the local warehouse because it is built into Python and avoids extra disk use (ADR 0005).

| To-Be component | Cloud target | Local PoC emulation |
| --- | --- | --- |
| Storage — Bronze | ADLS Gen2, immutable batches | `data/raw/` plus `data/bronze/` file copies; optional `bronze_*` tables in sqlite |
| Storage — Silver / Gold | Lakehouse or warehouse tables | sqlite database `data/poc/nordicgreen.db` with schemas emulated as table prefixes: `silver_*`, `gold_*`, `restricted_*` |
| Storage — Restricted PII | Separate container + RBAC | `restricted_*` tables in the same sqlite file, accessed only by steward scripts |
| Processing | dbt on DuckDB / warehouse SQL, Python for ingest | Python + sqlite SQL. Gold DDL remains the contract; types adapted to sqlite (`TEXT`, `REAL`, `INTEGER`) |
| Orchestration | Azure Data Factory or scheduled jobs | Python entrypoint / sequential scripts under `scripts/` |
| DQ | dbt tests + quarantine tables | Python checks and SQL assertions; failed rows written to `silver_quarantine` |
| BI | Power BI on Gold | SQL views and CSV extracts from `gold_*` tables |
| Secrets | Azure Key Vault | Local environment variable for the PoC token key; never committed |
| Lineage | Batch metadata + logs | Same `_source_system`, `_batch_id`, `_ingested_at`, `_transformation_version` columns |
| Catalog / IAM | Purview + Entra ID | Documented role matrix only; no cloud IAM in PoC |

Migration rule: PoC table names, grains, keys, and audit columns match Gold DDL. Cloud cutover changes the engine and storage path, not the business contract.
