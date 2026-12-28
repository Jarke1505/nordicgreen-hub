# ADR 0003 — Tenant contact PII tokenization

- Status: Accepted
- Date: 2026-12-28
- Deciders: Data Architecture, proposed DPO review before production
- Related: `docs/01_discovery.md`, `docs/02_as_is_audit.md`, `docs/03_data_model.md`

## Context

The building-manager file contains tenant contact name, email, and phone on every profiled row (217 / 217 names and phones; 207 / 217 email-like values). Discovery requires PII minimisation before analytical marts. Tenant self-service is out of MVP scope.

## Options

1. Load the spreadsheet into Gold and restrict the dashboard.
2. Drop all tenant attributes and keep waste only.
3. Tokenize contacts in a restricted zone; publish a sanitised Gold dimension.

## Decision

Split PII at Silver.

- Restricted table `restricted.tenant_contact_identity` holds name, email, phone, and the token map. Access is limited to property operations and data stewards.
- Gold `dim_tenant_contact_sanitized` stores `contact_token`, tenant company, building key, and `pii_masking_status`. Direct identifiers stay out of Gold.
- Token = keyed hash of normalised email (or name + phone when email is unusable). The hash key lives in the secret store.
- Free-text `manager_comment` is treated as potentially identifying and is not loaded to Gold.
- Development uses synthetic contacts only.

## Consequences

- Waste facts join to the sanitised tenant dimension.
- Re-identification requires the restricted map and an approved operational purpose.
- Masking status is visible to auditors without exposing the contact.

## GDPR / lineage impact

Lawful basis remains the controller’s legitimate interest for operations and CSRD reporting. Retention of restricted PII follows lease duration + 24 months, then anonymisation. Gold facts keep `_batch_id` so a waste row can still be traced to the source file without publishing the contact.
