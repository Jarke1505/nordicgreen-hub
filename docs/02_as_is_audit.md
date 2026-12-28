# NordicGreen Hub — As-Is Audit & Data Profiling

**Document status:** Draft for architecture design  
**Date:** 2026-12-28  
**Classification:** Internal / portfolio case  
**Owner:** Data Architecture  
**Related discovery:** `docs/01_discovery.md`  
**Profiling evidence:** `scripts/profile_data.py` run against `data/raw/`  
**Sample window:** 2026-10-01 to 2026-12-31 (15 buildings, Helsinki / Espoo / Vantaa)

The raw extracts in this portfolio case are synthetic. They reproduce the structure, grain, and defect patterns of the live sources described in discovery. All profiling figures below are taken from the actual `profile_data.py` output on those files.

---

## Source System Inventory

| System | Format | Frequency | Owner | Integration method (As-Is) | Main risks |
| --- | --- | --- | --- | --- | --- |
| IoT sensors and Helen / Fortum energy APIs | JSON hourly logs (`energy_iot_logs.json`) | Hourly, with late re-deliveries | Energy / technical management | Ad-hoc API dump or vendor portal export; no landing zone | Missing hours, negative and spike readings, duplicate meter-hours, blank `building_id`, mixed timestamps |
| ERP / finance | CSV invoice extract (`erp_utility_invoices.csv`) | Monthly close | Finance / controlling | Manual CSV export from ERP | Booked to 4 legal entities; `building_id` empty on every row; mixed date formats; blank amounts and entity ids; duplicate invoice lines |
| Building-manager workbook | CSV stand-in for Excel (`waste_and_tenants_manual.csv`) | Monthly, manual | Building managers | Email / shared folder; copy-paste between sheets | Typos in building and city names, duplicate rows, blank waste kg, tenant contact PII in an uncontrolled file |
| Finnish Meteorological Institute (FMI) | CSV daily means (`fmi_weather_daily.csv`) | Daily | Sustainability / energy (consumer); FMI (publisher) | Manual download or one-off API pull | Missing city-days, blank temperatures, city aliases (`HKI`, `Helsingfors`, `Vanda`), mixed dates |

There is no shared operational data store. Each consumer currently joins these sources in spreadsheets, using building names and local knowledge.

---

## Data Quality Profiling Summary

Profiling was executed with `py -3 scripts/profile_data.py` after `scripts/generate_dirty_data.py` wrote the four raw files.

### Volume

| Source file | Rows | Columns |
| --- | ---: | ---: |
| `energy_iot_logs.json` | 64,849 | 11 |
| `erp_utility_invoices.csv` | 42 | 16 |
| `waste_and_tenants_manual.csv` | 217 | 11 |
| `fmi_weather_daily.csv` | 276 | 5 |

Expected IoT coverage for the sample is 15 buildings × 2 meters × 92 days × 24 hours = **66,240** meter-hours. The profiler found **63,805** distinct valid meter-hours and **2,435** missing meter-hours versus that baseline (3.68%).

Expected FMI coverage is 92 days × 3 cities = **276** city-days. After date and city normalisation, **269** valid city-days remain; **7** city-days are missing versus expected.

### Nulls and blanks on key fields

| Source | Field | Blank / null | Share |
| --- | --- | ---: | ---: |
| IoT | `building_id` | 269 / 64,849 | 0.41% |
| IoT | `consumption_kwh` | 382 / 64,849 | 0.59% |
| IoT | `timestamp` | 0 / 64,849 | 0.00% |
| ERP | `building_id` | 42 / 42 | **100.00%** |
| ERP | `amount_eur` | 5 / 42 | 11.90% |
| ERP | `legal_entity_id` | 3 / 42 | 7.14% |
| ERP | `currency` | 3 / 42 | 7.14% |
| ERP | `invoice_date` | 1 / 42 | 2.38% |
| Waste / tenants | `waste_kg` | 13 / 217 | 5.99% |
| Waste / tenants | `building_name` | 11 / 217 | 5.07% |
| Waste / tenants | `contact_email` | 0 / 217 | 0.00% |
| FMI | `t_mean_c` | 4 / 276 | 1.45% |
| FMI | `observation_date` | 0 / 276 | 0.00% |

### Duplicates

| Source | Full-row duplicates | Additional grain duplicates |
| --- | ---: | --- |
| IoT | 18 | 786 duplicate meter-hour keys (`building_id` + `meter_id` + `energy_type` + `timestamp`) |
| ERP | 5 | 5 duplicate `invoice_id` values |
| Waste / tenants | 22 | 22 duplicate building-month-fraction-tenant keys |
| FMI | 4 | Full-row copies of city-day observations |

IoT grain duplicates exceed full-row duplicates because late re-deliveries reuse the same meter-hour with a new `record_id`.

### Anomalies

**Negative or implausible measures**

- IoT: **393** rows with negative `consumption_kwh`; **129** rows with `consumption_kwh` > 500.
- ERP: **1** negative `amount_eur` (credit note) and **1** comma-decimal amount.
- Waste: **3** negative `waste_kg` values and **3** comma-decimal weights.

**Inconsistent building and city names**

- IoT: **31** `building_name` values outside the 15 canonical names (examples: `Kampi Office Center`, `Aviapols Plaza`, `Kalasatamma Hub`).
- Waste / tenants: **30** distinct `building_name` values, of which **15** are non-canonical; **11** rows have a blank building name. City values include `HKI`, `helsinki`, `espoo`, and `vantaa`.
- FMI: city aliases `HKI`, `Helsingfors`, `ESPOO`, and `Vanda`.
- ERP: four legal entities only (`LE-1001`, `LE-1002`, `LE-1003`, `LE-2001`); no building identifier.

**Format drift**

- IoT timestamps: 64,590 ISO-8601 values and 259 values in `dd.mm.yyyy HH:MM`.
- ERP `invoice_date`: `dd.mm.yyyy` (16), `yyyymmdd` (8), `dd/mm/yyyy` (8), ISO (7), `dd Mon yyyy` (2), blank (1).
- ERP `utility_type` mixes `electricity` / `Electricity` and `water` / `Water`.
- FMI dates: ISO (248), `dd.mm.yyyy` (19), `dd/mm/yyyy` (9).
- FMI `t_mean_c` ranges from −7.3 °C to 12.8 °C, which is plausible for October–December in southern Finland.

**PII**

- Waste / tenants file contains `contact_full_name`, `contact_email`, and `contact_phone`.
- 217 / 217 rows carry a contact name and a `+358` phone number.
- 207 / 217 rows carry an email-like address; the remainder use a broken ` at ` form.
- 15 distinct contact names and 15 distinct emails are present.
- IoT, ERP, and FMI extracts contain no PII columns.

**Cross-source key gap**

- Shared business key across the four sources: **none**.
- IoT uses `building_id` (`HEL-001` …) with occasional blanks.
- ERP uses `legal_entity_id` only; `building_id` is blank on 42 / 42 invoice rows.
- Waste / tenants uses free-text `building_name` and has no `building_id`.
- FMI uses city name, with spelling variants.
- Mapping `legal_entity_id` → `building_id` is **not present** in the ERP extract.

---

## Key As-Is Pain Points & Risks

1. **No legal-entity to building allocation.** Finance can report utility cost for `LE-1001`…`LE-2001`, and operations can report kWh for `HEL-001`…`VAN-004`. Those two views cannot be reconciled at building grain. CSRD intensity (kWh/m², tCO₂e/m²) and the discovery KPI on invoice variance both depend on a governed allocation key that does not exist in the source systems today.

2. **No single building key.** IoT is the only source that carries `building_id`, and even that field is blank on 269 rows. Waste reporting depends on typed building names with typos, abbreviations, and Finnish diacritics. A name-based join will drop or double-count waste and tenant rows.

3. **PII sits in an uncontrolled manual file.** Tenant contact name, email, and phone travel with waste figures in the same spreadsheet extract. The file is copied by email, has no access logging, and is not minimised. This is a GDPR exposure for the controller and a blocker for loading the file into a shared analytical store as-is.

4. **Hourly energy is incomplete and internally inconsistent.** Missing meter-hours (2,435), negative readings (393), spikes (129), blank consumption (382), and duplicate meter-hours (786) mean a naive sum of the JSON dump is not a usable consumption fact. Gap handling and anomaly quarantine need explicit rules before monthly close.

5. **ERP extracts are not machine-stable.** Five date formats, blank amounts (11.90%), blank legal entity ids (7.14%), duplicate invoice ids, and mixed utility labels will break a strict parser. Credit notes must be retained as signed amounts, not treated as load errors.

6. **Weather normalisation is city-level and dirty.** FMI data can support heating normalisation, but city aliases, mixed dates, four blank temperatures, and seven missing city-days must be cleaned before degree-day calculation. Station-to-building mapping is still a reference-data task.

7. **Manual close process hides lineage.** Building managers, finance, and sustainability each keep a local copy. Restatements cannot be reconstructed from source to published KPI, which fails the CSRD auditability KPI in discovery.

8. **Duplicate and late data have no owner.** Re-delivered IoT rows, copy-pasted Excel rows, and repeated invoice lines are currently resolved by whoever prepares the monthly pack. The target platform needs deterministic deduplication and a quarantine path.

These findings set the design constraints for the next step: a canonical building master, a legal-entity allocation table, a restricted PII zone, and source-specific data-quality gates. Those choices will be recorded as ADRs before implementation.

---

## As-Is Data Chaos

```mermaid
flowchart TD
    subgraph Sources["Disconnected source systems"]
        IOT["Helen / Fortum / IoT JSON<br/>Hourly kWh, gaps, negatives, duplicates"]
        ERP["ERP invoice CSV<br/>4 legal entities, no building_id"]
        XLS["Building-manager spreadsheet<br/>Waste, tenants, typos, PII"]
        FMI["FMI daily CSV<br/>City temperature, aliases, gaps"]
    end

    subgraph Manual["Manual handling"]
        MAIL["Email and shared folders"]
        SHEET["Local Excel close packs"]
        GUESS["Name matching and local knowledge"]
    end

    subgraph Consumers["Consumers working from copies"]
        OPS["Building managers"]
        FIN["Finance"]
        ESG["Sustainability / CSRD"]
    end

    IOT --> MAIL
    ERP --> MAIL
    XLS --> MAIL
    FMI --> SHEET
    MAIL --> SHEET
    SHEET --> GUESS
    GUESS --> OPS
    GUESS --> FIN
    GUESS --> ESG

    STORE["Unified governed store<br/>Does not exist"]
    KEY["Shared building key<br/>Does not exist"]
    MAP["legal_entity to building_id map<br/>Does not exist"]

    SHEET -.-> STORE
    GUESS -.-> KEY
    ERP -.-> MAP
```
