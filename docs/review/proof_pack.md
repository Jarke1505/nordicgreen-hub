# NordicGreen Hub — Portfolio Proof Pack

**Audience:** Data Architect / Lead review  
**Date:** 2026-12-29  
**PoC batch:** `poc-6b5ccc46613c3e39`  
**Related:** [`docs/04_to_be_architecture.md`](../04_to_be_architecture.md), [`docs/05_poc_runbook.md`](../05_poc_runbook.md)

This pack is the review artefact for the local PoC. Figures below are taken from the verified `sqlite3` run, not from design estimates.

---

## End-to-End Lineage & Medallion Flow

Every landed row carries `_batch_id`. Gold facts also carry `_source_system`, `_ingested_at`, and `_transformation_version`. Direct tenant identifiers stop at the GDPR boundary: Bronze restricted landing and `restricted_tenant_contact_identity`. Gold keeps `contact_token` only.

```mermaid
flowchart LR
    subgraph Sources["Sources"]
        IOT["IoT / Helen / Fortum JSON"]
        ERP["ERP invoice CSV"]
        XLS["Building-manager Excel<br/>tenant PII"]
        FMI["FMI API / daily CSV"]
    end

    subgraph Bronze["Bronze — evidence, batch_id"]
        BRAW["bronze_energy / invoices / weather"]
        BPII["bronze_waste_manual<br/>restricted landing"]
    end

    subgraph Silver["Silver — conform"]
        TOK["PII tokenization"]
        QUA["Quarantine<br/>silver_quarantine"]
        SUR["Surviving keyed rows"]
    end

    subgraph Gold["Gold — Kimball star"]
        STAR["Dimensions, bridges, facts"]
        CSRD["CSRD / ESG views"]
    end

    IOT --> BRAW
    ERP --> BRAW
    FMI --> BRAW
    XLS --> BPII
    BRAW --> SUR
    BRAW --> QUA
    BPII --> TOK
    BPII --> QUA
    TOK --> SUR
    SUR --> STAR --> CSRD

    GDPR["GDPR boundary<br/>name, email, phone stay restricted"]
    BPII -.-> GDPR
    TOK -.-> GDPR
```

Lineage walk for a published figure: CSRD view → Gold fact → Silver surviving row → Bronze batch + source checksum.

---

## Quarantine & Exception Funnel

Bronze landed **65,384** source rows. Invalid or superseded rows were written to `silver_quarantine` with a reason code. Gold received only surviving, keyed records.

| Stage | Count | Notes |
| --- | ---: | --- |
| Bronze source rows | 65,384 | IoT 64,849 + ERP 42 + Excel 217 + FMI 276 |
| Silver surviving rows | 63,641 | Energy 63,173 + invoices 30 + waste 169 + weather 269 |
| Quarantine total | 1,719 | Rejected or superseded; not published to Gold |
| IoT superseded duplicates | 754 | Same meter-hour, later `record_id` kept |
| Missing value, all sources | 399 | IoT 382 + waste 13 + FMI 4 |
| IoT negative consumption | 393 | Quarantined; sign is not flipped |
| IoT spike `> 500 kWh` | 129 | Held for energy-manager review |
| Invoice allocation variance | 0.0 | Threshold 1% per legal entity and month |

The review request listed `399` missing values next to the IoT funnel. In the verified run, `399` is the cross-source missing-value total. IoT missing consumption is `382`.

Other quarantine reasons in the same run: IoT full-row duplicates 18, unresolved building names 11, missing invoice amount 5, duplicate invoice 4, missing legal entity 3, negative waste 3.

---

## 1-Page Data Contract & DQ Catalog

| Layer | Grain | Key checks | Criticality | Log |
| --- | --- | --- | --- | --- |
| Bronze | Source row + `_batch_id` + checksum | Extract not empty; required columns present | High | `etl_audit_log.bronze_load` |
| Silver energy | Building × meter × energy type × hour | Non-negative, unique grain, building resolved | High | `silver_quarantine`, `etl_audit_log.silver_conform` |
| Silver invoice | One surviving `invoice_id` | Amount and legal entity present; signed credit notes kept | High | `silver_quarantine` |
| Silver waste | Building × month × fraction × tenant | Building alias resolved; PII tokenized | High / GDPR | `restricted_tenant_contact_identity` |
| Gold star | Declared fact grains in `docs/03_data_model.md` | Unique keys, lineage not null, no direct PII columns | High | `dq_check_result` |
| Gold allocation | Invoice × building | Weights sum to 1.0; reconciliation ≤ 1% | High | `gold_vw_invoice_reconciliation` |

Verified DQ result: **11/11 PASS**.

| Check | Result |
| --- | --- |
| `bronze_energy_not_empty` | PASS |
| `gold_energy_non_negative` | PASS |
| `gold_energy_unique_grain` | PASS |
| `gold_energy_building_not_null` | PASS |
| `gold_waste_non_negative` | PASS |
| `gold_weather_unique_city_day` | PASS |
| `allocation_weights_sum_to_one` | PASS |
| `invoice_reconciliation_within_1pct` | PASS |
| `gold_has_no_direct_pii_columns` | PASS |
| `silver_waste_has_no_direct_pii_columns` | PASS |
| `gold_energy_lineage_not_null` | PASS |

Control tables: `etl_audit_log` records step status, row counts, duration, and errors. `dq_check_result` records the latest check outcome for the batch. Re-running the same `batch_id` replaces data rows and appends a new audit history.

---

## PoC → Cloud Migration & Risks

| Topic | Local PoC | Cloud target |
| --- | --- | --- |
| Engine | Python + `sqlite3` | Azure EU landing; query engine Snowflake, Microsoft Fabric, or Databricks |
| Contract | Table prefixes `bronze_*`, `silver_*`, `gold_*` | Same grains, keys, and audit columns |
| IAM / GDPR | Documented role split; synthetic PII | Entra ID, restricted container, Key Vault salt |
| Orchestration | `scripts/run_poc.py` | Scheduled jobs + dbt tests |
| Cost | Local disk only | FinOps guide **< €400 / month** |

Local PoC limits at scale:

- `sqlite3` is single-writer and has no native warehouse RBAC.
- Bronze IoT is stored row-wise in one file; cloud Bronze should land Parquet on object storage.
- The PoC does not prove concurrent BI, CI, or multi-environment promotion.
- Emission factors and HDD reference values are versioned placeholders for the portfolio case.

Migration plan:

1. Keep Gold grains and audit columns unchanged.
2. Move Bronze to EU object storage; run Silver/Gold in dbt.
3. Replace Python DQ assertions with dbt tests plus the same quarantine reasons.
4. Add CI: `dbt build`, contract tests, and a PII-column scan on Gold.
5. Re-estimate compute after the first production month; stay inside the FinOps cap or raise a new ADR.

---

## 10-Minute Demo Talk Track

1. **Business outcome.** The portfolio needs building-level ESG/CSRD figures. Sources do not share a building key, and invoices sit on legal entities. The platform publishes a star schema that finance can reconcile and an auditor can trace.
2. **Control of dirty data.** Bronze keeps evidence. Silver quarantines 1,719 bad or duplicate rows instead of silently correcting them. Negative IoT readings stay out of Gross Energy Consumption.
3. **GDPR by design.** Tenant name, email, and phone never enter Gold. The demo shows `contact_token` in the sanitised dimension and the restricted identity table on the other side of the boundary.
4. **Operability and cost.** The same `batch_id` reloads without duplicates. DQ is 11/11 PASS, allocation variance is 0.0, and the cloud design stays batch-oriented under the €400 monthly cap.
