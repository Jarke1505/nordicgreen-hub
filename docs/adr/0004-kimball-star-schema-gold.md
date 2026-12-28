# ADR 0004 — Kimball star schema in Gold

- Status: Accepted
- Date: 2026-12-28
- Deciders: Data Architecture
- Replaces: star-schema portion of the earlier combined Medallion + star-schema draft
- Related: `docs/03_data_model.md`, `dbt_project/models/gold/schema_gold_ddl.sql`, `docs/04_to_be_architecture.md`, `docs/adr/0001-medallion-architecture.md`

## Context

Gold must serve several consumer grains from the same conformed keys: hourly energy operations, monthly finance allocation, waste events, weather normalisation, and CSRD intensity. Discovery consumers include building managers, finance, sustainability, executives, and auditors. The logical model already defines `dim_building`, `dim_legal_entity`, `bridge_entity_building_allocation`, and the four facts.

The Gold shape must stay simple for BI, stable for CSRD restatement, and cheap to query at 15–40 buildings.

## Decision

Implement Gold as a Kimball star schema.

- Conformed dimensions: building, legal entity, date, emission factor, sanitised tenant contact.
- Bridges: legal-entity allocation, city aliases, building-name aliases.
- Facts at declared grains: energy hourly, allocated utility invoices, waste events, weather daily.
- SCD Type 2 on building, legal entity, allocation, emission factor, and tenant assignment.

BI and auditor extracts join facts to dimensions. They do not reconstruct business rules from Bronze.

## Consequences

- Dashboard queries stay as star joins on `building_sk` and `date_sk`.
- Allocation and emission-factor versions remain visible on the fact row.
- New measures are added as facts or degenerate attributes, not as extra source joins in the BI tool.
- Silver must deliver conformed keys; Gold does not repair dirty source names.
- GDPR / lineage: Gold holds sanitised tenant keys; fact rows keep batch and transformation version for CSRD.

## Alternatives Considered

| Alternative | Why not chosen |
| --- | --- |
| Data Vault in Gold | Hubs and links help enterprise integration, but Gold consumers need a reporting model. Vault overhead is unjustified at this portfolio size. Vault can still be introduced later in Silver if source systems multiply. |
| One Big Table | Mixes hourly energy, invoices, waste, and weather into a sparse wide table. Grain collisions and SCD handling become opaque for audit. |
| Source-aligned marts only | Finance and sustainability would keep separate building keys, repeating the As-Is reconciliation gap. |
