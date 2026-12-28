"""Bronze landing: source-grain rows plus ingest metadata."""

from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from poc.config import SOURCE_FILES
from poc.parse import is_blank

REQUIRED_COLUMNS = {
    "IOT_HELEN_FORTUM": [
        "record_id",
        "building_id",
        "building_name",
        "meter_id",
        "energy_type",
        "timestamp",
        "consumption_kwh",
    ],
    "ERP_FINANCE": [
        "invoice_id",
        "legal_entity_id",
        "utility_type",
        "period_start",
        "period_end",
        "invoice_date",
        "amount_eur",
    ],
    "BUILDING_MANAGER_XLS": [
        "building_name",
        "city",
        "report_month",
        "waste_fraction",
        "waste_kg",
        "tenant_company",
        "contact_full_name",
        "contact_email",
        "contact_phone",
    ],
    "FMI_OPEN_DATA": ["observation_date", "city", "station", "t_mean_c"],
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def file_checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def derive_batch_id() -> str:
    digest = hashlib.sha256()
    for source_system, path in SOURCE_FILES.items():
        if not path.exists():
            raise FileNotFoundError(f"Missing source file: {path}")
        digest.update(source_system.encode("utf-8"))
        digest.update(file_checksum(path).encode("utf-8"))
    return "poc-" + digest.hexdigest()[:16]


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def validate_source_schema(source_system: str, rows: list[dict]) -> None:
    required = REQUIRED_COLUMNS[source_system]
    if not rows:
        raise ValueError(f"{source_system} extract is empty")
    missing = [col for col in required if col not in rows[0]]
    if missing:
        raise ValueError(f"{source_system} missing columns: {missing}")


def load_bronze(conn: sqlite3.Connection, batch_id: str) -> dict[str, int]:
    ingested_at = utc_now()
    counts: dict[str, int] = {}

    energy_path = SOURCE_FILES["IOT_HELEN_FORTUM"]
    energy_checksum = file_checksum(energy_path)
    with energy_path.open(encoding="utf-8") as handle:
        energy_rows = json.load(handle)
    validate_source_schema("IOT_HELEN_FORTUM", energy_rows)
    conn.executemany(
        """
        INSERT INTO bronze_energy_iot (
            record_id, building_id, building_name, city, meter_id, energy_type,
            timestamp, consumption_kwh, unit, supplier, quality_flag,
            _source_system, _batch_id, _ingested_at, _checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row.get("record_id"),
                row.get("building_id"),
                row.get("building_name"),
                row.get("city"),
                row.get("meter_id"),
                row.get("energy_type"),
                row.get("timestamp"),
                None if row.get("consumption_kwh") is None else str(row.get("consumption_kwh")),
                row.get("unit"),
                row.get("supplier"),
                row.get("quality_flag"),
                "IOT_HELEN_FORTUM",
                batch_id,
                ingested_at,
                energy_checksum,
            )
            for row in energy_rows
        ],
    )
    counts["bronze_energy_iot"] = len(energy_rows)

    invoice_path = SOURCE_FILES["ERP_FINANCE"]
    invoice_checksum = file_checksum(invoice_path)
    invoice_rows = _read_csv(invoice_path)
    validate_source_schema("ERP_FINANCE", invoice_rows)
    conn.executemany(
        """
        INSERT INTO bronze_erp_invoices (
            invoice_id, legal_entity_id, legal_entity_name, supplier, utility_type,
            period_start, period_end, invoice_date, quantity, uom, amount_eur, vat_eur,
            currency, cost_center, building_id, notes,
            _source_system, _batch_id, _ingested_at, _checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row.get("invoice_id"),
                row.get("legal_entity_id"),
                row.get("legal_entity_name"),
                row.get("supplier"),
                row.get("utility_type"),
                row.get("period_start"),
                row.get("period_end"),
                row.get("invoice_date"),
                row.get("quantity"),
                row.get("uom"),
                row.get("amount_eur"),
                row.get("vat_eur"),
                row.get("currency"),
                row.get("cost_center"),
                row.get("building_id"),
                row.get("notes"),
                "ERP_FINANCE",
                batch_id,
                ingested_at,
                invoice_checksum,
            )
            for row in invoice_rows
        ],
    )
    counts["bronze_erp_invoices"] = len(invoice_rows)

    waste_path = SOURCE_FILES["BUILDING_MANAGER_XLS"]
    waste_checksum = file_checksum(waste_path)
    waste_rows = _read_csv(waste_path)
    validate_source_schema("BUILDING_MANAGER_XLS", waste_rows)
    conn.executemany(
        """
        INSERT INTO bronze_waste_manual (
            building_name, city, report_month, waste_fraction, waste_kg, tenant_company,
            contact_full_name, contact_email, contact_phone, leased_area_m2, manager_comment,
            _source_system, _batch_id, _ingested_at, _checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row.get("building_name"),
                row.get("city"),
                row.get("report_month"),
                row.get("waste_fraction"),
                row.get("waste_kg"),
                row.get("tenant_company"),
                row.get("contact_full_name"),
                row.get("contact_email"),
                row.get("contact_phone"),
                row.get("leased_area_m2"),
                row.get("manager_comment"),
                "BUILDING_MANAGER_XLS",
                batch_id,
                ingested_at,
                waste_checksum,
            )
            for row in waste_rows
        ],
    )
    counts["bronze_waste_manual"] = len(waste_rows)

    weather_path = SOURCE_FILES["FMI_OPEN_DATA"]
    weather_checksum = file_checksum(weather_path)
    weather_rows = _read_csv(weather_path)
    validate_source_schema("FMI_OPEN_DATA", weather_rows)
    conn.executemany(
        """
        INSERT INTO bronze_fmi_weather (
            observation_date, city, station, t_mean_c, source,
            _source_system, _batch_id, _ingested_at, _checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                row.get("observation_date"),
                row.get("city"),
                row.get("station"),
                row.get("t_mean_c"),
                row.get("source"),
                "FMI_OPEN_DATA",
                batch_id,
                ingested_at,
                weather_checksum,
            )
            for row in weather_rows
        ],
    )
    counts["bronze_fmi_weather"] = len(weather_rows)

    manifest = [
        ("IOT_HELEN_FORTUM", energy_path.name, energy_checksum, len(energy_rows)),
        ("ERP_FINANCE", invoice_path.name, invoice_checksum, len(invoice_rows)),
        ("BUILDING_MANAGER_XLS", waste_path.name, waste_checksum, len(waste_rows)),
        ("FMI_OPEN_DATA", weather_path.name, weather_checksum, len(weather_rows)),
    ]
    conn.executemany(
        """
        INSERT INTO bronze_ingest_manifest (
            batch_id, source_system, source_file, checksum_sha256, row_count, ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        [(batch_id, system, name, checksum, count, ingested_at) for system, name, checksum, count in manifest],
    )
    conn.commit()
    loaded_rows = (
        counts["bronze_energy_iot"]
        + counts["bronze_erp_invoices"]
        + counts["bronze_waste_manual"]
        + counts["bronze_fmi_weather"]
    )
    counts["rows_in"] = loaded_rows
    counts["rows_out"] = loaded_rows
    return counts


def bronze_blank_count(rows: list[sqlite3.Row], column: str) -> int:
    return sum(1 for row in rows if is_blank(row[column]))
