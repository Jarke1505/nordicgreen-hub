"""SQLite helpers and schema for the local PoC."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS etl_audit_log (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    step_name TEXT NOT NULL,
    status TEXT NOT NULL,
    rows_in INTEGER,
    rows_out INTEGER,
    rows_quarantine INTEGER,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    duration_ms INTEGER,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS dq_check_result (
    check_run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    check_name TEXT NOT NULL,
    status TEXT NOT NULL,
    expected TEXT,
    actual TEXT,
    details TEXT,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bronze_ingest_manifest (
    batch_id TEXT NOT NULL,
    source_system TEXT NOT NULL,
    source_file TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (batch_id, source_system)
);

CREATE TABLE IF NOT EXISTS bronze_energy_iot (
    bronze_row_id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT,
    building_id TEXT,
    building_name TEXT,
    city TEXT,
    meter_id TEXT,
    energy_type TEXT,
    timestamp TEXT,
    consumption_kwh TEXT,
    unit TEXT,
    supplier TEXT,
    quality_flag TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _checksum TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bronze_erp_invoices (
    bronze_row_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT,
    legal_entity_id TEXT,
    legal_entity_name TEXT,
    supplier TEXT,
    utility_type TEXT,
    period_start TEXT,
    period_end TEXT,
    invoice_date TEXT,
    quantity TEXT,
    uom TEXT,
    amount_eur TEXT,
    vat_eur TEXT,
    currency TEXT,
    cost_center TEXT,
    building_id TEXT,
    notes TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _checksum TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bronze_waste_manual (
    bronze_row_id INTEGER PRIMARY KEY AUTOINCREMENT,
    building_name TEXT,
    city TEXT,
    report_month TEXT,
    waste_fraction TEXT,
    waste_kg TEXT,
    tenant_company TEXT,
    contact_full_name TEXT,
    contact_email TEXT,
    contact_phone TEXT,
    leased_area_m2 TEXT,
    manager_comment TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _checksum TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS bronze_fmi_weather (
    bronze_row_id INTEGER PRIMARY KEY AUTOINCREMENT,
    observation_date TEXT,
    city TEXT,
    station TEXT,
    t_mean_c TEXT,
    source TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _checksum TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_quarantine (
    quarantine_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_system TEXT NOT NULL,
    source_record_id TEXT,
    reason_code TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS silver_energy_hourly (
    building_id TEXT NOT NULL,
    meter_id TEXT NOT NULL,
    energy_type TEXT NOT NULL,
    hour_start_ts TEXT NOT NULL,
    consumption_kwh REAL NOT NULL,
    supplier TEXT,
    source_record_id TEXT,
    dq_status TEXT NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    PRIMARY KEY (building_id, meter_id, energy_type, hour_start_ts, _batch_id)
);

CREATE TABLE IF NOT EXISTS silver_invoice (
    invoice_id TEXT NOT NULL,
    legal_entity_id TEXT NOT NULL,
    utility_type TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    invoice_date TEXT,
    amount_eur REAL NOT NULL,
    supplier TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    PRIMARY KEY (invoice_id, _batch_id)
);

CREATE TABLE IF NOT EXISTS silver_waste_event (
    building_id TEXT NOT NULL,
    report_month TEXT NOT NULL,
    waste_fraction TEXT NOT NULL,
    tenant_company TEXT NOT NULL,
    contact_token TEXT,
    waste_kg REAL NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    PRIMARY KEY (building_id, report_month, waste_fraction, tenant_company, _batch_id)
);

CREATE TABLE IF NOT EXISTS silver_weather_daily (
    canonical_city TEXT NOT NULL,
    observation_date TEXT NOT NULL,
    t_mean_c REAL NOT NULL,
    hdd_s17 REAL NOT NULL,
    fmi_station TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    PRIMARY KEY (canonical_city, observation_date, _batch_id)
);

CREATE TABLE IF NOT EXISTS restricted_tenant_contact_identity (
    contact_token TEXT PRIMARY KEY,
    contact_full_name TEXT,
    contact_email TEXT,
    contact_phone TEXT,
    pii_masking_status TEXT NOT NULL,
    lease_end_date TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_dim_date (
    date_sk INTEGER PRIMARY KEY,
    calendar_date TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,
    is_weekend INTEGER NOT NULL,
    is_month_end INTEGER NOT NULL,
    month_start TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_dim_building (
    building_sk INTEGER PRIMARY KEY,
    building_id TEXT NOT NULL,
    building_name TEXT NOT NULL,
    canonical_city TEXT NOT NULL,
    gross_floor_area_m2 REAL NOT NULL,
    heating_type TEXT NOT NULL,
    is_active INTEGER NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_dim_legal_entity (
    legal_entity_sk INTEGER PRIMARY KEY,
    legal_entity_id TEXT NOT NULL,
    legal_entity_name TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_dim_emission_factor (
    emission_factor_sk INTEGER PRIMARY KEY,
    energy_type TEXT NOT NULL,
    geography TEXT NOT NULL,
    scope TEXT NOT NULL,
    factor_kgco2e_per_kwh REAL NOT NULL,
    factor_version TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_dim_tenant_contact_sanitized (
    tenant_contact_sk INTEGER PRIMARY KEY,
    contact_token TEXT NOT NULL,
    tenant_company TEXT NOT NULL,
    building_sk INTEGER NOT NULL,
    pii_masking_status TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_bridge_entity_building_allocation (
    allocation_sk INTEGER PRIMARY KEY,
    legal_entity_sk INTEGER NOT NULL,
    building_sk INTEGER NOT NULL,
    utility_type TEXT NOT NULL,
    allocation_weight REAL NOT NULL,
    allocation_method TEXT NOT NULL,
    allocation_key_version TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_bridge_city_alias (
    alias_value TEXT PRIMARY KEY,
    canonical_city TEXT NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_bridge_building_name_alias (
    alias_value TEXT PRIMARY KEY,
    building_id TEXT NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_fact_energy_hourly (
    energy_hourly_sk INTEGER PRIMARY KEY,
    building_sk INTEGER NOT NULL,
    date_sk INTEGER NOT NULL,
    emission_factor_sk INTEGER,
    meter_id TEXT NOT NULL,
    energy_type TEXT NOT NULL,
    hour_start_ts TEXT NOT NULL,
    consumption_kwh REAL NOT NULL,
    scope2_kgco2e REAL,
    supplier TEXT,
    dq_status TEXT NOT NULL,
    is_estimated INTEGER NOT NULL,
    source_record_id TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _transformation_version TEXT NOT NULL,
    UNIQUE (building_sk, meter_id, energy_type, hour_start_ts)
);

CREATE TABLE IF NOT EXISTS gold_fact_utility_invoices (
    utility_invoice_sk INTEGER PRIMARY KEY,
    building_sk INTEGER NOT NULL,
    legal_entity_sk INTEGER NOT NULL,
    date_sk INTEGER NOT NULL,
    invoice_id TEXT NOT NULL,
    utility_type TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    invoice_amount_eur REAL NOT NULL,
    allocated_amount_eur REAL NOT NULL,
    allocation_weight REAL NOT NULL,
    allocation_method TEXT NOT NULL,
    allocation_key_version TEXT NOT NULL,
    supplier TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _transformation_version TEXT NOT NULL,
    UNIQUE (invoice_id, building_sk, allocation_key_version)
);

CREATE TABLE IF NOT EXISTS gold_fact_waste_events (
    waste_event_sk INTEGER PRIMARY KEY,
    building_sk INTEGER NOT NULL,
    tenant_contact_sk INTEGER,
    date_sk INTEGER NOT NULL,
    report_month TEXT NOT NULL,
    waste_fraction TEXT NOT NULL,
    waste_kg REAL NOT NULL,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _transformation_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gold_fact_weather_daily (
    weather_daily_sk INTEGER PRIMARY KEY,
    date_sk INTEGER NOT NULL,
    canonical_city TEXT NOT NULL,
    t_mean_c REAL NOT NULL,
    hdd_s17 REAL NOT NULL,
    fmi_station TEXT,
    _source_system TEXT NOT NULL,
    _batch_id TEXT NOT NULL,
    _ingested_at TEXT NOT NULL,
    _transformation_version TEXT NOT NULL,
    UNIQUE (canonical_city, date_sk)
);
"""

BATCH_TABLES = [
    "bronze_ingest_manifest",
    "bronze_energy_iot",
    "bronze_erp_invoices",
    "bronze_waste_manual",
    "bronze_fmi_weather",
    "silver_quarantine",
    "silver_energy_hourly",
    "silver_invoice",
    "silver_waste_event",
    "silver_weather_daily",
    "restricted_tenant_contact_identity",
    "gold_dim_building",
    "gold_dim_legal_entity",
    "gold_dim_emission_factor",
    "gold_dim_tenant_contact_sanitized",
    "gold_bridge_entity_building_allocation",
    "gold_bridge_city_alias",
    "gold_bridge_building_name_alias",
    "gold_fact_energy_hourly",
    "gold_fact_utility_invoices",
    "gold_fact_waste_events",
    "gold_fact_weather_daily",
]


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = DELETE")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def delete_batch(conn: sqlite3.Connection, batch_id: str) -> None:
    for table in BATCH_TABLES:
        column = "batch_id" if table == "bronze_ingest_manifest" else "_batch_id"
        conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (batch_id,))
    conn.execute("DELETE FROM dq_check_result WHERE batch_id = ?", (batch_id,))
    conn.commit()


def table_counts(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    counts = []
    for name in tables:
        counts.append((name, conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]))
    return counts
