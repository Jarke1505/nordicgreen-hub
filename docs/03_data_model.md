# NordicGreen Hub — Conceptual & Logical Data Model

**Document status:** Draft for target architecture  
**Date:** 2026-12-28  
**Classification:** Internal / portfolio case  
**Owner:** Data Architecture  
**Related:** `docs/01_discovery.md`, `docs/02_as_is_audit.md`  
**Decisions:** `docs/adr/0001-medallion-architecture.md`, `docs/adr/0002-legal-entity-building-allocation.md`, `docs/adr/0003-pii-tokenization.md`, `docs/adr/0004-kimball-star-schema-gold.md`  
**Gold DDL draft:** `dbt_project/models/gold/schema_gold_ddl.sql`

---

## Modeling Approach Rationale

NordicGreen Hub publishes building-level energy, cost, waste, and carbon figures for CSRD. The As-Is audit showed why a single reporting table cannot be loaded from the source files:

- IoT uses `building_id`, with 269 blank keys, 2,435 missing meter-hours, 393 negative readings, and 786 duplicate meter-hours.
- ERP invoices sit on four legal entities; `building_id` is blank on 42 / 42 rows.
- The building-manager file uses free-text names, 15 non-canonical spellings, and tenant PII on every row.
- FMI uses city names with aliases (`HKI`, `Helsingfors`, `Vanda`) and seven missing city-days.

The model therefore uses two complementary patterns.

**Medallion (Bronze → Silver → Gold)** separates evidence from published figures.

| Layer | Role | Grain |
| --- | --- | --- |
| Bronze | Immutable landing of JSON, CSV, and spreadsheet extracts, plus ingest metadata | Source grain, including duplicates and PII |
| Silver | Parsed types, canonical keys, quarantine, PII split, surviving business records | Conformed operational grain |
| Gold | Star schema for dashboards, finance reconciliation, and CSRD evidence | Reporting grain |

Bronze is the replay and audit store. Silver is where dirty source rules run. Gold is what consumers query. This matches the discovery constraints: batch processing, modest volume, lineage, and EU residency.

**Kimball star schema** is the Gold reporting shape. Energy managers need hourly profiles; finance needs allocated invoice cost; sustainability needs monthly intensity and Scope 2. A star keeps those queries as fact-to-dimension joins on conformed keys (`building_sk`, `date_sk`, `legal_entity_sk`).

**Bridge and alias references** close the key gaps that sources do not provide:

- `bridge_entity_building_allocation` maps `legal_entity_id` to `building_id` with weights (ADR 0002).
- `bridge_city_alias` maps `HKI`, `Helsingfors`, `ESPOO`, `Vanda`, and lower-case city strings to canonical `Helsinki`, `Espoo`, and `Vantaa`.
- `bridge_building_name_alias` maps spreadsheet and IoT name variants (`Kampi Office Center`, `Töölö Commercial House`) to `building_id`.

These bridges are governed reference data. They are versioned, owned, and cited in lineage. Spreadsheet joins on typed names are retired for published KPIs.

PII follows a split path (ADR 0003): restricted identity store for stewards, `dim_tenant_contact_sanitized` for Gold.

---

## Business Glossary

| Term | Definition | Unit / values | Notes |
| --- | --- | --- | --- |
| Active Building | A portfolio building whose `dim_building` row is current, `is_active = true`, and whose validity window covers the reporting date | Count of buildings | MVP portfolio is 15; the model does not hard-code that count |
| Gross Energy Consumption | Sum of surviving metered electricity and district-heat readings for a building and period, after duplicate removal and quarantine of invalid readings | kWh | Gap-filled estimates are excluded from the gross metered total unless a labelled estimate measure is requested |
| Weather-Normalized Heating | District-heat consumption adjusted with Heating Degree Days from FMI city temperature | kWh | Formula in Data Quality & Normalization Rules; published only when FMI coverage meets the threshold |
| Heating Degree Day (HDD) | Daily heat demand proxy: `max(0, 17 − t_mean_c)` using canonical city temperature | °C·day | Base 17 °C follows the Finnish S17 convention |
| Scope 1 Emissions | Direct emissions from sources owned or controlled by the reporting entity | tCO₂e | MVP reserves the measure; fleet, refrigerants, and on-site combustion accounting are out of discovery scope. Gold stores the term so the CSRD pack can show a documented zero or exclusion |
| Scope 2 Emissions | Indirect emissions from purchased electricity and district heat | tCO₂e | `consumption_kwh × emission_factor` using the versioned factor for energy type, geography, and period. Location-based factors for MVP |
| Allocation Key | Versioned weight that distributes a legal-entity invoice amount to buildings | Share 0–1 | Primary method: approved bridge weights. Fallback: gross floor area. See ADR 0002 |
| PII Masking Status | Classification of a tenant contact after Silver processing | `TOKENIZED`, `PARTIAL_TOKEN`, `QUARANTINED`, `ANONYMIZED` | Gold exposes status and `contact_token` only |
| Canonical City | One of `Helsinki`, `Espoo`, `Vantaa` after alias resolution | Name | Required join key between `dim_building` and `fact_weather_daily` |
| Surviving Reading | The single IoT row kept for a meter-hour after duplicate resolution | Row | Latest `_ingested_at`, then highest `record_id` |

---

## Conceptual & Logical ER Diagram

Gold star schema. Restricted PII identity sits outside the reporting mart and is shown only to document the token split.

```mermaid
erDiagram
    dim_legal_entity ||--o{ bridge_entity_building_allocation : allocates
    dim_building ||--o{ bridge_entity_building_allocation : receives
    dim_building ||--o{ bridge_building_name_alias : known_as
    dim_building }o--|| dim_date : valid_on
    dim_building }o--|| fact_weather_daily : city_weather
    dim_date ||--o{ fact_energy_hourly : calendar
    dim_date ||--o{ fact_utility_invoices : calendar
    dim_date ||--o{ fact_waste_events : calendar
    dim_date ||--o{ fact_weather_daily : calendar
    dim_building ||--o{ fact_energy_hourly : consumes
    dim_building ||--o{ fact_utility_invoices : charged
    dim_building ||--o{ fact_waste_events : generates
    dim_legal_entity ||--o{ fact_utility_invoices : booked_to
    dim_emission_factor ||--o{ fact_energy_hourly : factors
    dim_building ||--o{ dim_tenant_contact_sanitized : occupies
    dim_tenant_contact_sanitized ||--o{ fact_waste_events : reported_by
    restricted_tenant_contact_identity ||--|| dim_tenant_contact_sanitized : tokenizes
    bridge_city_alias }o--|| fact_weather_daily : canonical_city

    dim_building {
        bigint building_sk PK
        string building_id
        string building_name
        string canonical_city
        decimal gross_floor_area_m2
        string heating_type
        boolean is_active
        date valid_from
        date valid_to
        boolean is_current
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    dim_legal_entity {
        bigint legal_entity_sk PK
        string legal_entity_id
        string legal_entity_name
        date valid_from
        date valid_to
        boolean is_current
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    bridge_entity_building_allocation {
        bigint allocation_sk PK
        bigint legal_entity_sk FK
        bigint building_sk FK
        string utility_type
        decimal allocation_weight
        string allocation_method
        string allocation_key_version
        date valid_from
        date valid_to
        boolean is_current
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    dim_date {
        int date_sk PK
        date calendar_date
        int year
        int month
        int day
        boolean is_month_end
    }

    dim_emission_factor {
        bigint emission_factor_sk PK
        string energy_type
        string geography
        string scope
        decimal factor_kgco2e_per_kwh
        string factor_version
        date valid_from
        date valid_to
        boolean is_current
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    fact_energy_hourly {
        bigint energy_hourly_sk PK
        bigint building_sk FK
        int date_sk FK
        bigint emission_factor_sk FK
        string meter_id
        string energy_type
        timestamp hour_start_ts
        decimal consumption_kwh
        decimal scope2_kgco2e
        string dq_status
        boolean is_estimated
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    fact_utility_invoices {
        bigint utility_invoice_sk PK
        bigint building_sk FK
        bigint legal_entity_sk FK
        int date_sk FK
        string invoice_id
        string utility_type
        decimal invoice_amount_eur
        decimal allocated_amount_eur
        decimal allocation_weight
        string allocation_method
        string allocation_key_version
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    fact_waste_events {
        bigint waste_event_sk PK
        bigint building_sk FK
        bigint tenant_contact_sk FK
        int date_sk FK
        string report_month
        string waste_fraction
        decimal waste_kg
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    fact_weather_daily {
        bigint weather_daily_sk PK
        int date_sk FK
        string canonical_city
        decimal t_mean_c
        decimal hdd_s17
        string fmi_station
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    dim_tenant_contact_sanitized {
        bigint tenant_contact_sk PK
        string contact_token
        string tenant_company
        bigint building_sk FK
        string pii_masking_status
        date valid_from
        date valid_to
        boolean is_current
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    restricted_tenant_contact_identity {
        string contact_token PK
        string contact_full_name
        string contact_email
        string contact_phone
        string pii_masking_status
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    bridge_city_alias {
        string alias_value PK
        string canonical_city
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }

    bridge_building_name_alias {
        string alias_value PK
        string building_id
        string _source_system
        string _batch_id
        timestamp _ingested_at
    }
```

`restricted_tenant_contact_identity` is not a Gold reporting table. It is included so the PII boundary is visible: Gold holds `contact_token` and `pii_masking_status`; name, email, and phone remain in the restricted zone.

---

## Data Quality & Normalization Rules

Rules run in Silver. Gold receives surviving, keyed, and flagged rows. Failed rows go to quarantine with `_batch_id` and a reason code.

### IoT negative readings and duplicates

Profiling found 393 negative `consumption_kwh` values, 129 spikes above 500 kWh, 382 blank consumption values, 18 full-row duplicates, and 786 duplicate meter-hour keys.

1. Parse timestamps to `Europe/Helsinki` hour start. Accept ISO-8601 and `dd.mm.yyyy HH:MM`.
2. Resolve blank `building_id` through `meter_id` when the meter register maps the meter to one building. Otherwise quarantine (`DQ_MISSING_BUILDING`).
3. Drop exact full-row duplicates.
4. For the same `building_id` + `meter_id` + `energy_type` + `hour_start_ts`, keep the surviving reading: latest `_ingested_at`, then highest `record_id`. Mark the others `DQ_DUPLICATE_SUPERSEDED`.
5. Negative consumption is physically invalid for these import meters. Quarantine (`DQ_NEGATIVE_CONSUMPTION`). Do not flip the sign and do not publish the hour.
6. Blank consumption is quarantined (`DQ_MISSING_VALUE`).
7. Spike readings above the building-meter threshold (Silver default: 500 kWh for the MVP sample profile) are quarantined (`DQ_SPIKE`) pending energy-manager review.
8. Missing hours stay missing in `fact_energy_hourly`. Completeness is measured against the expected meter-hour calendar. If a later release adds gap-fill, estimated hours are stored with `is_estimated = true` and a method id, and Gross Energy Consumption continues to use metered surviving readings only.

Published hourly facts therefore contain non-negative, deduplicated, keyed readings. Monthly completeness uses observed surviving hours over expected hours.

### Heating Degree Days and FMI normalisation

FMI profiling found city aliases, mixed dates, four blank temperatures, and seven missing city-days.

1. Resolve `city` through `bridge_city_alias` to `canonical_city`.
2. Parse `observation_date` from ISO, `dd.mm.yyyy`, and `dd/mm/yyyy`.
3. Drop full-row duplicates. Keep one temperature per canonical city and date.
4. Compute `hdd_s17 = GREATEST(0, 17 - t_mean_c)` on `fact_weather_daily`.
5. Join weather to buildings on `dim_building.canonical_city`. Station mapping is documented on the weather fact (`fmi_station`).

Building-month HDD:

```text
HDD_actual = SUM(hdd_s17) for canonical_city and calendar days in the month
```

Weather-normalized heating for a heated building:

```text
Q_norm = Q_actual * (HDD_ref / HDD_actual)
```

- `Q_actual` is Gross Energy Consumption for `energy_type = district_heating`.
- `HDD_ref` is the reference-period HDD sum for the same city (documented FMI climate normal, stored as versioned reference data).
- If `HDD_actual = 0`, publish `Q_actual` and set normalisation status to `NOT_APPLICABLE`.
- Coverage rule: valid FMI days / calendar days in the month must be at least 0.95. Below that threshold, weather-normalized heating is withheld and the building-month is flagged `DQ_WEATHER_COVERAGE`.
- Missing FMI days are not imputed in MVP.

This supports the discovery KPI: weather-normalised district-heat intensity for heated buildings, with FMI station coverage documented per municipality.

### ERP invoice allocation to buildings

Profiling found 100% blank `building_id`, four legal entities, five duplicate invoice ids, five blank amounts, three blank legal entity ids, and mixed date and decimal formats.

1. Parse dates from ISO, `dd.mm.yyyy`, `dd/mm/yyyy`, `yyyymmdd`, and `dd Mon yyyy`.
2. Parse amounts with `.` or `,` decimals. Keep signed amounts so credit notes remain credits.
3. Standardise `utility_type` to `electricity`, `district_heating`, `water`.
4. Drop duplicate `invoice_id` rows, keeping the latest ingest.
5. Quarantine rows with blank `legal_entity_id` or blank `amount_eur`.
6. Allocate each surviving invoice with ADR 0002:

```text
allocated_amount_eur = invoice_amount_eur * allocation_weight
```

Primary weights come from the current `bridge_entity_building_allocation` row for `legal_entity_id` + `utility_type` + invoice period. Weights must sum to 1.0.

Area-based fallback, used only when no approved weight set exists:

```text
allocation_weight_b = gross_floor_area_m2_b / SUM(gross_floor_area_m2) 
                      for buildings linked to the entity on period_end
allocation_method   = AREA_FALLBACK
```

7. Gold grain is one row per `invoice_id` × `building_id`. `invoice_amount_eur` is repeated for reconciliation; `allocated_amount_eur` is the building share.
8. Control total: for each legal entity and month, `SUM(allocated_amount_eur)` must match `SUM(invoice_amount_eur)` within 1.0%, excluding quarantined invoices. This is the discovery reconciliation KPI.

### Waste file deduplication and PII masking

Profiling found 22 full-row duplicates, 11 blank building names, 15 non-canonical names, 13 blank `waste_kg`, 3 negative weights, and PII on every row.

1. Resolve `building_name` through `bridge_building_name_alias`. Blank or unresolved names go to quarantine.
2. Resolve `city` through `bridge_city_alias`.
3. Parse `report_month` from `yyyy-mm` and `yyyy/mm`. Parse `waste_kg` with `.` or `,` decimals.
4. Drop exact duplicates. For the same building + month + waste fraction + tenant company, keep the latest ingest.
5. Quarantine negative or blank `waste_kg`.
6. Normalise email: lower-case, trim, replace ` at ` with `@`.
7. Build `contact_token` as a keyed hash of the normalised email; if email is unusable, hash normalised name + phone.
8. Write name, email, and phone only to `restricted.tenant_contact_identity`.
9. Write `dim_tenant_contact_sanitized` with `contact_token`, tenant company, `building_sk`, and `pii_masking_status`:
   - `TOKENIZED` — usable email or name+phone produced a token
   - `PARTIAL_TOKEN` — token built from incomplete contact fields
   - `QUARANTINED` — contact cannot be tokenized
   - `ANONYMIZED` — retention elapsed; restricted identifiers removed
10. Drop `manager_comment` before Gold.
11. `fact_waste_events` joins to the sanitised tenant key. Direct identifiers are absent from Gold.

---

## Grain & SCD Strategy

### Fact grain

| Fact | Grain (one row) | Measures | Degenerate / notes |
| --- | --- | --- | --- |
| `fact_energy_hourly` | Building × meter × energy type × hour start | `consumption_kwh`, `scope2_kgco2e` | `meter_id`, `dq_status`, `is_estimated` |
| `fact_utility_invoices` | Invoice × building after allocation | `invoice_amount_eur`, `allocated_amount_eur`, `allocation_weight` | `invoice_id`, `allocation_method`, `allocation_key_version` |
| `fact_waste_events` | Building × report month × waste fraction × sanitised tenant | `waste_kg` | `report_month` also rolls up through `date_sk` (month-end date) |
| `fact_weather_daily` | Canonical city × observation date | `t_mean_c`, `hdd_s17` | Joined to buildings by city, not by building_sk |

### Dimension SCD

| Dimension / bridge | SCD type | Why |
| --- | --- | --- |
| `dim_building` | Type 2 | Floor area, heating type, city, and active flag change intensity and allocation fallback; CSRD comparatives need the version that was valid in the period |
| `dim_legal_entity` | Type 2 | Legal name and status changes must not rewrite closed invoice history |
| `bridge_entity_building_allocation` | Type 2 | Weight changes are effective-dated; closed months keep the allocation key version used at publication |
| `dim_date` | Type 0 | Calendar attributes are fixed |
| `dim_emission_factor` | Type 2 | Factor versions are part of CSRD lineage; a new national factor opens a new row |
| `dim_tenant_contact_sanitized` | Type 2 | Tenant-to-building assignment changes over leases; `pii_masking_status` updates on the current row when retention anonymises the contact |
| `bridge_city_alias` | Type 1 | Alias corrections overwrite the lookup; weather facts store the canonical city used at load |
| `bridge_building_name_alias` | Type 1 | Name corrections overwrite the lookup; facts store `building_sk` |

Every Gold table carries `_source_system`, `_batch_id`, and `_ingested_at`. Facts also carry `_transformation_version` so a published KPI can be tied to the rule set that produced it. Restatements insert a new batch; they do not silently overwrite a previously published CSRD figure.
