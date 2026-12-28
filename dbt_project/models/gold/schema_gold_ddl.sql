-- NordicGreen Hub — Gold star schema DDL draft
-- Dialect: DuckDB / ANSI SQL
-- Related: docs/03_data_model.md
-- ADRs: 0001 Medallion, 0002 allocation, 0003 PII tokenization, 0004 star schema
--
-- Audit keys on every loaded table:
--   _source_system  originating system or reference-data owner
--   _batch_id       ingest or publication batch
--   _ingested_at    load timestamp (UTC)
-- Facts also carry _transformation_version for CSRD restatement lineage.
--
-- restricted.tenant_contact_identity is created here to show the PII boundary.
-- It is not part of the Gold reporting mart.

CREATE SCHEMA IF NOT EXISTS gold;
CREATE SCHEMA IF NOT EXISTS restricted;

-- ---------------------------------------------------------------------------
-- Dimensions
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS gold.dim_date (
    date_sk        INTEGER      NOT NULL,
    calendar_date  DATE         NOT NULL,
    year           INTEGER      NOT NULL,
    quarter        INTEGER      NOT NULL,
    month          INTEGER      NOT NULL,
    day            INTEGER      NOT NULL,
    day_of_week    INTEGER      NOT NULL,
    is_weekend     BOOLEAN      NOT NULL,
    is_month_end   BOOLEAN      NOT NULL,
    month_start    DATE         NOT NULL,
    PRIMARY KEY (date_sk),
    UNIQUE (calendar_date)
);

COMMENT ON TABLE gold.dim_date IS
    'Type 0 calendar. date_sk = YYYYMMDD.';

CREATE TABLE IF NOT EXISTS gold.dim_building (
    building_sk           BIGINT         NOT NULL,
    building_id           VARCHAR        NOT NULL,
    building_name         VARCHAR        NOT NULL,
    canonical_city        VARCHAR        NOT NULL,
    gross_floor_area_m2   DECIMAL(12, 2) NOT NULL,
    heating_type          VARCHAR        NOT NULL,
    is_active             BOOLEAN        NOT NULL,
    valid_from            DATE           NOT NULL,
    valid_to              DATE           NOT NULL,
    is_current            BOOLEAN        NOT NULL,
    _source_system        VARCHAR        NOT NULL,
    _batch_id             VARCHAR        NOT NULL,
    _ingested_at          TIMESTAMP      NOT NULL,
    PRIMARY KEY (building_sk)
);

COMMENT ON TABLE gold.dim_building IS
    'SCD Type 2 building master. Canonical city is Helsinki, Espoo, or Vantaa.';
COMMENT ON COLUMN gold.dim_building.building_id IS
    'Durable business key, e.g. HEL-001.';
COMMENT ON COLUMN gold.dim_building.gross_floor_area_m2 IS
    'Used for intensity metrics and area-based invoice allocation fallback.';

CREATE TABLE IF NOT EXISTS gold.dim_legal_entity (
    legal_entity_sk    BIGINT     NOT NULL,
    legal_entity_id    VARCHAR    NOT NULL,
    legal_entity_name  VARCHAR    NOT NULL,
    valid_from         DATE       NOT NULL,
    valid_to           DATE       NOT NULL,
    is_current         BOOLEAN    NOT NULL,
    _source_system     VARCHAR    NOT NULL,
    _batch_id          VARCHAR    NOT NULL,
    _ingested_at       TIMESTAMP  NOT NULL,
    PRIMARY KEY (legal_entity_sk)
);

COMMENT ON TABLE gold.dim_legal_entity IS
    'SCD Type 2 legal entities that receive ERP utility invoices.';

CREATE TABLE IF NOT EXISTS gold.dim_emission_factor (
    emission_factor_sk       BIGINT         NOT NULL,
    energy_type              VARCHAR        NOT NULL,
    geography                VARCHAR        NOT NULL,
    scope                    VARCHAR        NOT NULL,
    factor_kgco2e_per_kwh    DECIMAL(12, 6) NOT NULL,
    factor_version           VARCHAR        NOT NULL,
    valid_from               DATE           NOT NULL,
    valid_to                 DATE           NOT NULL,
    is_current               BOOLEAN        NOT NULL,
    _source_system           VARCHAR        NOT NULL,
    _batch_id                VARCHAR        NOT NULL,
    _ingested_at             TIMESTAMP      NOT NULL,
    PRIMARY KEY (emission_factor_sk)
);

COMMENT ON TABLE gold.dim_emission_factor IS
    'SCD Type 2 emission factors. MVP uses location-based Scope 2 factors for electricity and district heat.';
COMMENT ON COLUMN gold.dim_emission_factor.scope IS
    'SCOPE_1 or SCOPE_2. Scope 1 rows may exist as documented exclusions in MVP.';

CREATE TABLE IF NOT EXISTS gold.dim_tenant_contact_sanitized (
    tenant_contact_sk    BIGINT     NOT NULL,
    contact_token        VARCHAR    NOT NULL,
    tenant_company       VARCHAR    NOT NULL,
    building_sk          BIGINT     NOT NULL,
    pii_masking_status   VARCHAR    NOT NULL,
    valid_from           DATE       NOT NULL,
    valid_to             DATE       NOT NULL,
    is_current           BOOLEAN    NOT NULL,
    _source_system       VARCHAR    NOT NULL,
    _batch_id            VARCHAR    NOT NULL,
    _ingested_at         TIMESTAMP  NOT NULL,
    PRIMARY KEY (tenant_contact_sk),
    FOREIGN KEY (building_sk) REFERENCES gold.dim_building (building_sk)
);

COMMENT ON TABLE gold.dim_tenant_contact_sanitized IS
    'SCD Type 2 sanitised tenant dimension. Direct identifiers are excluded; see restricted.tenant_contact_identity.';
COMMENT ON COLUMN gold.dim_tenant_contact_sanitized.contact_token IS
    'Keyed hash of normalised contact fields. Not reversible without the restricted map and secret key.';
COMMENT ON COLUMN gold.dim_tenant_contact_sanitized.pii_masking_status IS
    'TOKENIZED, PARTIAL_TOKEN, QUARANTINED, or ANONYMIZED.';

-- ---------------------------------------------------------------------------
-- Bridges and aliases
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS gold.bridge_entity_building_allocation (
    allocation_sk           BIGINT         NOT NULL,
    legal_entity_sk         BIGINT         NOT NULL,
    building_sk             BIGINT         NOT NULL,
    utility_type            VARCHAR        NOT NULL,
    allocation_weight       DECIMAL(12, 8) NOT NULL,
    allocation_method       VARCHAR        NOT NULL,
    allocation_key_version  VARCHAR        NOT NULL,
    valid_from              DATE           NOT NULL,
    valid_to                DATE           NOT NULL,
    is_current              BOOLEAN        NOT NULL,
    _source_system          VARCHAR        NOT NULL,
    _batch_id               VARCHAR        NOT NULL,
    _ingested_at            TIMESTAMP      NOT NULL,
    PRIMARY KEY (allocation_sk),
    FOREIGN KEY (legal_entity_sk) REFERENCES gold.dim_legal_entity (legal_entity_sk),
    FOREIGN KEY (building_sk) REFERENCES gold.dim_building (building_sk)
);

COMMENT ON TABLE gold.bridge_entity_building_allocation IS
    'SCD Type 2 allocation key from legal entity to building. Weights for one entity, utility type, and validity window sum to 1.0.';
COMMENT ON COLUMN gold.bridge_entity_building_allocation.allocation_method IS
    'APPROVED_WEIGHT or AREA_FALLBACK.';

CREATE TABLE IF NOT EXISTS gold.bridge_city_alias (
    alias_value      VARCHAR    NOT NULL,
    canonical_city   VARCHAR    NOT NULL,
    _source_system   VARCHAR    NOT NULL,
    _batch_id        VARCHAR    NOT NULL,
    _ingested_at     TIMESTAMP  NOT NULL,
    PRIMARY KEY (alias_value)
);

COMMENT ON TABLE gold.bridge_city_alias IS
    'Type 1 lookup from source city strings (HKI, Helsingfors, Vanda, lower case) to Helsinki, Espoo, Vantaa.';

CREATE TABLE IF NOT EXISTS gold.bridge_building_name_alias (
    alias_value     VARCHAR    NOT NULL,
    building_id     VARCHAR    NOT NULL,
    _source_system  VARCHAR    NOT NULL,
    _batch_id       VARCHAR    NOT NULL,
    _ingested_at    TIMESTAMP  NOT NULL,
    PRIMARY KEY (alias_value)
);

COMMENT ON TABLE gold.bridge_building_name_alias IS
    'Type 1 lookup from spreadsheet and IoT building-name variants to building_id.';

-- ---------------------------------------------------------------------------
-- Facts
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS gold.fact_energy_hourly (
    energy_hourly_sk         BIGINT         NOT NULL,
    building_sk              BIGINT         NOT NULL,
    date_sk                  INTEGER        NOT NULL,
    emission_factor_sk       BIGINT,
    meter_id                 VARCHAR        NOT NULL,
    energy_type              VARCHAR        NOT NULL,
    hour_start_ts            TIMESTAMP      NOT NULL,
    consumption_kwh          DECIMAL(18, 6) NOT NULL,
    scope2_kgco2e            DECIMAL(18, 6),
    supplier                 VARCHAR,
    dq_status                VARCHAR        NOT NULL,
    is_estimated             BOOLEAN        NOT NULL,
    source_record_id         VARCHAR,
    _source_system           VARCHAR        NOT NULL,
    _batch_id                VARCHAR        NOT NULL,
    _ingested_at             TIMESTAMP      NOT NULL,
    _transformation_version  VARCHAR        NOT NULL,
    PRIMARY KEY (energy_hourly_sk),
    FOREIGN KEY (building_sk) REFERENCES gold.dim_building (building_sk),
    FOREIGN KEY (date_sk) REFERENCES gold.dim_date (date_sk),
    FOREIGN KEY (emission_factor_sk) REFERENCES gold.dim_emission_factor (emission_factor_sk),
    UNIQUE (building_sk, meter_id, energy_type, hour_start_ts)
);

COMMENT ON TABLE gold.fact_energy_hourly IS
    'Grain: one surviving reading per building, meter, energy type, and hour. Negative and duplicate source rows are excluded.';
COMMENT ON COLUMN gold.fact_energy_hourly.consumption_kwh IS
    'Non-negative metered kWh. Estimated gap-fill, if introduced later, is flagged with is_estimated.';

CREATE TABLE IF NOT EXISTS gold.fact_utility_invoices (
    utility_invoice_sk       BIGINT         NOT NULL,
    building_sk              BIGINT         NOT NULL,
    legal_entity_sk          BIGINT         NOT NULL,
    date_sk                  INTEGER        NOT NULL,
    invoice_id               VARCHAR        NOT NULL,
    utility_type             VARCHAR        NOT NULL,
    period_start             DATE           NOT NULL,
    period_end               DATE           NOT NULL,
    invoice_amount_eur       DECIMAL(18, 2) NOT NULL,
    allocated_amount_eur     DECIMAL(18, 2) NOT NULL,
    allocation_weight        DECIMAL(12, 8) NOT NULL,
    allocation_method        VARCHAR        NOT NULL,
    allocation_key_version   VARCHAR        NOT NULL,
    supplier                 VARCHAR,
    _source_system           VARCHAR        NOT NULL,
    _batch_id                VARCHAR        NOT NULL,
    _ingested_at             TIMESTAMP      NOT NULL,
    _transformation_version  VARCHAR        NOT NULL,
    PRIMARY KEY (utility_invoice_sk),
    FOREIGN KEY (building_sk) REFERENCES gold.dim_building (building_sk),
    FOREIGN KEY (legal_entity_sk) REFERENCES gold.dim_legal_entity (legal_entity_sk),
    FOREIGN KEY (date_sk) REFERENCES gold.dim_date (date_sk),
    UNIQUE (invoice_id, building_sk, allocation_key_version)
);

COMMENT ON TABLE gold.fact_utility_invoices IS
    'Grain: one allocated row per invoice_id and building. invoice_amount_eur is the legal-entity source amount; allocated_amount_eur is the building share.';
COMMENT ON COLUMN gold.fact_utility_invoices.date_sk IS
    'Invoice date, or period_end when invoice_date is missing after quarantine review.';

CREATE TABLE IF NOT EXISTS gold.fact_waste_events (
    waste_event_sk           BIGINT         NOT NULL,
    building_sk              BIGINT         NOT NULL,
    tenant_contact_sk        BIGINT,
    date_sk                  INTEGER        NOT NULL,
    report_month             VARCHAR        NOT NULL,
    waste_fraction           VARCHAR        NOT NULL,
    waste_kg                 DECIMAL(18, 3) NOT NULL,
    _source_system           VARCHAR        NOT NULL,
    _batch_id                VARCHAR        NOT NULL,
    _ingested_at             TIMESTAMP      NOT NULL,
    _transformation_version  VARCHAR        NOT NULL,
    PRIMARY KEY (waste_event_sk),
    FOREIGN KEY (building_sk) REFERENCES gold.dim_building (building_sk),
    FOREIGN KEY (tenant_contact_sk) REFERENCES gold.dim_tenant_contact_sanitized (tenant_contact_sk),
    FOREIGN KEY (date_sk) REFERENCES gold.dim_date (date_sk)
);

COMMENT ON TABLE gold.fact_waste_events IS
    'Grain: one surviving waste row per building, report month, waste fraction, and sanitised tenant. PII columns are absent.';

CREATE TABLE IF NOT EXISTS gold.fact_weather_daily (
    weather_daily_sk         BIGINT         NOT NULL,
    date_sk                  INTEGER        NOT NULL,
    canonical_city           VARCHAR        NOT NULL,
    t_mean_c                 DECIMAL(6, 2)  NOT NULL,
    hdd_s17                  DECIMAL(6, 2)  NOT NULL,
    fmi_station              VARCHAR,
    _source_system           VARCHAR        NOT NULL,
    _batch_id                VARCHAR        NOT NULL,
    _ingested_at             TIMESTAMP      NOT NULL,
    _transformation_version  VARCHAR        NOT NULL,
    PRIMARY KEY (weather_daily_sk),
    FOREIGN KEY (date_sk) REFERENCES gold.dim_date (date_sk),
    UNIQUE (canonical_city, date_sk)
);

COMMENT ON TABLE gold.fact_weather_daily IS
    'Grain: one canonical city and observation date. hdd_s17 = GREATEST(0, 17 - t_mean_c).';

-- ---------------------------------------------------------------------------
-- Restricted PII identity store (not a Gold mart)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS restricted.tenant_contact_identity (
    contact_token        VARCHAR    NOT NULL,
    contact_full_name    VARCHAR,
    contact_email        VARCHAR,
    contact_phone        VARCHAR,
    pii_masking_status   VARCHAR    NOT NULL,
    lease_end_date       DATE,
    _source_system       VARCHAR    NOT NULL,
    _batch_id            VARCHAR    NOT NULL,
    _ingested_at         TIMESTAMP  NOT NULL,
    PRIMARY KEY (contact_token)
);

COMMENT ON TABLE restricted.tenant_contact_identity IS
    'Restricted PII map. Name, email, and phone stay here. Gold stores contact_token only. Access is limited to property operations and data stewards.';
COMMENT ON COLUMN restricted.tenant_contact_identity.contact_email IS
    'Direct identifier. Not replicated to gold.dim_tenant_contact_sanitized.';
