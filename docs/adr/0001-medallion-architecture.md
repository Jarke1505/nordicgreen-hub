# ADR 0001 — Medallion architecture

- Status: Accepted
- Date: 2026-12-28
- Deciders: Data Architecture
- Replaces: earlier combined Medallion + star-schema draft
- Related: `docs/02_as_is_audit.md`, `docs/04_to_be_architecture.md`, `docs/adr/0004-kimball-star-schema-gold.md`

## Context

NordicGreen Hub must publish auditable CSRD figures from four dirty sources. The As-Is audit found missing IoT hours, duplicate meter-hours, ERP invoices without `building_id`, spreadsheet name drift, and tenant PII in the same file as waste. Discovery requires lineage from each published KPI to the source batch, GDPR minimisation, and a monthly platform run-rate at or below €400.

A direct ETL from source files into reporting tables would mix evidence, cleaning, and publication in one hop. That makes restatement, quarantine, and PII control hard to prove.

## Decision

Use Medallion layers: Bronze → Silver → Gold.

- **Bronze** stores immutable source-grain batches and ingest metadata.
- **Silver** parses, conforms keys, applies DQ rules, quarantines failed rows, and splits PII.
- **Gold** publishes the reporting star schema and CSRD marts.

Consumers query Gold. Auditors can walk Gold → Silver → Bronze by `_batch_id`.

## Consequences

- Restatements rebuild Silver and Gold from Bronze; published monthly figures keep a publication record.
- Quarantine is visible: negative IoT readings, unresolved building names, and blank legal entities do not enter Gold silently.
- PII originals stay in restricted Bronze; Gold receives tokens only.
- Storage cost rises versus a single curated table, still small at this volume if Bronze is tiered.
- Pipeline count rises: each source has a Bronze land and a Silver conform step.
- GDPR / lineage: every Gold row keeps `_source_system`, `_batch_id`, `_ingested_at`, and `_transformation_version`.

## Alternatives Considered

| Alternative | Why not chosen |
| --- | --- |
| Direct ETL into reporting tables | No durable evidence layer; restatement and CSRD lineage cannot be reconstructed cleanly. |
| Two-layer staging + mart | Staging often mutates; Bronze immutability and Silver quarantine would be implicit. |
| Streaming lakehouse | Volume and freshness targets do not justify 24/7 compute under the FinOps cap. |
