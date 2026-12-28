# ADR 0002 — Legal-entity to building allocation

- Status: Accepted
- Date: 2026-12-28
- Deciders: Data Architecture, Finance (owner of invoice grain)
- Related: `docs/02_as_is_audit.md`, `docs/03_data_model.md`

## Context

ERP invoices are booked to four legal entities (`LE-1001`, `LE-1002`, `LE-1003`, `LE-2001`). Profiling found `building_id` blank on 42 of 42 invoice rows. Building-level cost, intensity, and the discovery reconciliation KPI (≤ 1.0% variance per legal entity per month) need a governed allocation.

## Options

1. Leave invoices at legal-entity grain and allocate only in Excel.
2. Infer building from supplier or cost centre text.
3. Maintain an effective-dated bridge with explicit weights; fall back to gross floor area when a weight set is missing.

## Decision

Introduce `bridge_entity_building_allocation` as versioned reference data.

- Primary rule: apply the approved allocation weight for `legal_entity_id` + `utility_type` + invoice period.
- Weights for one entity, utility type, and validity window must sum to 1.0.
- Fallback: if no approved weight set exists, allocate by `gross_floor_area_m2` of buildings linked to that entity on the invoice period end date.
- Credit notes keep their sign and use the same weights.
- Invoices with blank `legal_entity_id`, or with no linked buildings, go to quarantine.

Area-based fallback is labelled `allocation_method = AREA_FALLBACK` so auditors can separate approved weights from fallback.

## Consequences

- Gold `fact_utility_invoices` stores one row per `invoice_id` × `building_id`.
- Finance can still sum back to the legal-entity invoice total.
- The bridge is SCD Type 2; a weight change does not rewrite closed months without a restatement.

## GDPR / lineage impact

The bridge contains no personal data. Each allocated amount stores `allocation_key_version`, `_batch_id`, and the source `invoice_id`.
