# NordicGreen Hub — Discovery

**Document status:** Draft for stakeholder review  
**Date:** 2026-12-28  
**Classification:** Internal / portfolio case  
**Owner:** Data Architecture  
**Audience:** Property operations, finance, sustainability, IT, and executive sponsors

---

## Executive Summary & Business Goal

NordicGreen Hub is a reporting platform for energy consumption and carbon footprint (ESG / CSRD) for a Finnish commercial property management company. The portfolio currently comprises **15 buildings** in Helsinki, Espoo, and Vantaa.

Today, sustainability reporting depends on fragmented operational data: hourly energy feeds from Helen and Fortum (with gaps), utility invoices in the ERP that are booked against legal entities rather than buildings, manually maintained Excel files from building managers (waste and tenants, with duplicates, typos, and personal data), and outdoor temperature from the Finnish Meteorological Institute (FMI) for heating normalisation.

The business goal is to produce **building-level, auditable, and timely** energy, waste, and carbon figures that operations can act on, finance can reconcile, and sustainability can use for CSRD disclosure. The MVP will establish a governed data path from the four source families into a reporting layer, with explicit data lineage, GDPR controls, and documented architectural decisions.

Success is defined as: monthly building-level energy and carbon reports that reconcile to invoiced consumption within an agreed tolerance, heating figures normalised with FMI temperature, and a lineage trail that an auditor can follow from a published KPI back to the source record.

---

## Stakeholders & Data Consumers

| Role | Data needed | Format | Frequency |
| --- | --- | --- | --- |
| Building managers (property operations) | Building-level electricity, district heat, water, and waste; missing-meter alerts; tenant occupancy context | Dashboard + Excel export | Daily operational view; monthly close |
| Energy / technical managers | Hourly consumption profiles, heating vs. outdoor temperature, anomaly flags, meter coverage | Dashboard + time-series extracts (CSV/Parquet) | Hourly to daily |
| Finance / controlling | Invoice-to-building allocation, cost per m², variance vs. budget, legal-entity totals | Excel / CSV reconciled to ERP | Monthly |
| Sustainability / ESG lead | Scope 2 (and selected Scope 3 category 5 waste) emissions, intensity metrics (kWh/m², tCO₂e/m²), CSRD-ready evidence pack | Report pack (PDF/Excel) + lineage export | Quarterly; annual CSRD cycle |
| Executive management | Portfolio KPIs, year-on-year trend, buildings above intensity threshold | Executive dashboard | Monthly |
| External auditor / assurance | Source-to-report lineage, calculation rules, restatement history, access logs | Audit export (CSV + lineage graph) | On request; annual assurance |
| Data platform / IT operations | Pipeline health, freshness, volume, cost, failed loads | Monitoring dashboard + alerts | Continuous |
| Tenants (future, out of MVP) | Their leased-area consumption share | Tenant portal / PDF | Monthly |

---

## Measurable Success KPIs

1. **Reporting completeness:** ≥ 98% of building-month energy records published for the 15-building portfolio within 5 business days after month-end, with documented gap-filling rules for missing hourly intervals.
2. **Invoice reconciliation:** Absolute variance between allocated ERP utility cost and the sum of building-level allocated cost ≤ 1.0% per legal entity per month.
3. **Heating normalisation quality:** Weather-normalised district-heat intensity (kWh/m², degree-day adjusted with FMI temperature) available for 100% of heated buildings each month, with FMI station coverage documented per municipality.
4. **CSRD auditability:** 100% of published carbon and energy KPIs have end-to-end lineage (source system, ingest timestamp, transformation version, emission factor version) retrievable within 1 business day of an auditor request.

---

## Non-Functional Requirements (NFR)

### Latency and freshness

| Data product | Target freshness | Notes |
| --- | --- | --- |
| Hourly energy (Helen/Fortum / IoT) | Available in the curated layer within 4 hours of source availability | Gaps and late-arriving intervals are expected; late data is accepted up to T+72h |
| FMI outdoor temperature | Daily refresh by 08:00 EET/EEST | Used for heating normalisation, not for operational control |
| ERP utility invoices | Available within 1 business day of ERP extract | Monthly financial close is the binding cadence |
| Building-manager Excel (waste, tenants) | Available within 1 business day of validated upload | Manual source; validation SLA is part of the product |
| Monthly ESG / finance reports | Published by business day 5 after month-end | Executive and CSRD consumers |

Interactive dashboards: p95 query latency ≤ 3 seconds for portfolio and building views over the last 24 months.

### SLA

- Platform availability for reporting consumers: **99.5%** during business hours (07:00–18:00 EET/EEST, Mon–Fri), excluding planned maintenance windows announced 5 business days in advance.
- Pipeline recovery: failed daily loads restored within **4 hours** during business hours.
- Data incident communication: stakeholders notified within **1 business day** when a published monthly figure is restated.

### Volume estimates

Assumptions for sizing: 15 buildings; mixed electricity, district heat, and water meters; hourly grain; invoice and Excel volumes remain modest relative to IoT.

| Stream | Current (15 buildings) | In 3 years (planning case: 40 buildings, more sub-meters) |
| --- | --- | --- |
| Hourly energy / IoT JSON | ~0.4–0.8 million rows/year; ~50–150 MB/year raw | ~2–4 million rows/year; ~0.5–1 GB/year raw |
| ERP invoices (CSV/XML) | ~2–5 thousand invoice lines/year | ~8–15 thousand lines/year |
| Building-manager Excel | ~15–40 workbooks/month; tens of MB/year | ~40–100 workbooks/month |
| FMI temperature | 3 municipalities × hourly/daily series; negligible vs. energy | Same municipalities plus possible additional cities; still small |
| Curated / mart storage | Low single-digit GB including history | Low tens of GB with 7-year CSRD retention |
| Concurrent dashboard users | 10–20 | 30–50 |

The architecture must remain cost-efficient at this scale. The design priority is **correctness, lineage, and operability**, not high-throughput streaming.

### FinOps / budget constraints

- MVP cloud run-rate target: **≤ €400 / month** for compute, storage, and orchestration in an EU region, excluding one-off implementation labour.
- Prefer managed, serverless, or schedule-based batch services over always-on clusters. Hourly IoT data does not justify a 24/7 streaming estate for MVP.
- Storage tiering: raw landing retained per policy; curated history kept queryable; older raw payloads moved to cheaper object storage.
- Cost allocation tags: environment, data domain (energy, finance, waste, weather), and owner.
- Any design that would push monthly run-rate above the target requires an ADR with a quantified alternative.

---

## Compliance, Security & GDPR

### Personal data (PII)

Building-manager Excel files contain tenant and contact information (names, emails, phone numbers, lease identifiers). These fields are **personal data** under GDPR.

- Lawful basis for MVP: legitimate interest of the controller (property operations and statutory sustainability reporting), documented in the processing record. Tenant-level disclosure products are out of MVP scope.
- PII is ingested only into a restricted raw zone, classified at column level, and **minimised** before analytical marts. Reporting marts use tenant keys or aggregated occupancy, not direct identifiers, unless a named operational use case is approved.
- Access to PII is role-based, logged, and limited to property operations and data stewards.
- Excel uploads are scanned for unexpected PII columns; free-text notes are treated as potentially identifying.

### Data retention

| Data class | Retention (MVP proposal) | Rationale |
| --- | --- | --- |
| Raw IoT / API payloads | 24 months online, then archive to 7 years | Operational replay vs. CSRD evidence |
| ERP invoice extracts | 7 years | Finnish accounting and audit practice |
| Building-manager Excel originals | 7 years in restricted storage | Source evidence; contains PII |
| Curated energy, waste, emissions facts | 7 years | CSRD comparative periods and assurance |
| PII in curated tenant dimension | Duration of lease + 24 months, then anonymise | GDPR storage limitation |
| Pipeline and access logs | 24 months | Security and auditability |

Retention periods will be confirmed with the controller’s DPO before production use. This portfolio case records the proposed baseline.

### EU data residency

All persistent data, backups, logs, and processing for NordicGreen Hub remain in the **EU/EEA**. Preferred region: Finland or another EU region with a documented transfer assessment. FMI is a Finnish public API; Helen and Fortum feeds are treated as EU-origin operational data. No production copy is placed in a non-EU region.

### Security

- Encryption in transit (TLS) and at rest for all stores.
- Secrets for Helen, Fortum, ERP, and FMI credentials held in a managed secret store; never in source control or Excel.
- Separate environments for development and production; production PII is not copied to development. Development uses masked or synthetic tenant data.
- Least-privilege identities for pipelines; human access via named accounts and MFA.

### Auditability and lineage for CSRD

CSRD assurance requires that a published figure can be reconstructed.

- Every curated table carries source system, source file or API request id, ingest timestamp, and transformation version.
- Emission factors, floor areas, allocation keys (legal entity → building), and weather-normalisation parameters are versioned reference data.
- Restatements are append-only: a corrected monthly figure does not overwrite the previously published value without a recorded reason.
- Lineage is queryable from KPI to source for energy, waste, invoice allocation, and carbon calculation.
- Architectural choices that affect lineage, retention, or allocation logic are recorded as ADRs under `docs/adr/`.

---

## Key Assumptions & Out of Scope (MVP)

### Key assumptions

1. The portfolio remains **15 buildings** for MVP; the data model must not hard-code that count.
2. Helen and Fortum (or building IoT gateways exposing equivalent APIs) can provide hourly electricity and district-heat series, with known gaps that the platform must detect and flag.
3. ERP invoices can be extracted on a monthly cadence as CSV or XML; a legal-entity-to-building allocation key will be maintained as governed reference data, even if it starts as a controlled spreadsheet.
4. Building managers will continue to submit waste and tenant Excel files; the platform validates and quarantines bad files rather than silently correcting them.
5. FMI open data is sufficient for outdoor temperature in Helsinki, Espoo, and Vantaa; station-to-building mapping is a documented reference table.
6. Floor area (m²) and heating type per building are available from the property master and are treated as slowly changing reference data.
7. Emission factors for Finnish electricity and district heat will be taken from published national or supplier factors and versioned; the MVP does not build a full Scope 3 inventory.
8. The controller has, or will appoint, a data owner for energy, finance, and tenant data.
9. English is the working language for architecture artefacts; Finnish labels may appear in source extracts and UI later.

### Out of scope (MVP)

- Real-time building automation, setpoint control, or integration that writes back to BMS/IoT devices.
- Tenant self-service portal and tenant-level billing (sub-metering recharge).
- Full CSRD ESRS narrative reporting, double-materiality assessment, and EU Taxonomy alignment tooling.
- Scope 1 fleet, refrigerants, and capital-goods (embodied carbon) accounting.
- Automated OCR of PDF invoices; ERP structured extracts are the financial source of truth.
- Multi-country portfolios and non-EU data residency.
- Advanced forecasting / ML optimisation of energy use.
- Replacement of the ERP, property master, or building-manager Excel process; NordicGreen Hub consumes and governs those sources.

---

## High-Level Business Context

```mermaid
flowchart LR
    subgraph Sources["Data sources"]
        IOT["IoT sensors and Helen / Fortum APIs<br/>Hourly energy JSON, gaps"]
        ERP["ERP / finance<br/>Utility invoices CSV/XML<br/>Legal-entity grain"]
        XLS["Building-manager Excel<br/>Waste and tenants<br/>Manual, duplicates, PII"]
        FMI["FMI public API<br/>Outdoor temperature"]
    end

    subgraph Platform["NordicGreen Hub"]
        ING["Ingest and raw landing<br/>EU residency"]
        DQ["Validation, PII controls,<br/>gap and duplicate handling"]
        CUR["Curated building-level<br/>energy, cost, waste, weather"]
        CARB["Carbon and intensity<br/>calculations with lineage"]
    end

    subgraph Consumers["Data consumers"]
        OPS["Building and energy managers"]
        FIN["Finance / controlling"]
        ESG["Sustainability / CSRD"]
        EXE["Executive management"]
        AUD["Auditor / assurance"]
    end

    IOT --> ING
    ERP --> ING
    XLS --> ING
    FMI --> ING
    ING --> DQ --> CUR --> CARB
    CUR --> OPS
    CUR --> FIN
    CARB --> ESG
    CARB --> EXE
    CARB --> AUD
    CUR --> AUD
```
