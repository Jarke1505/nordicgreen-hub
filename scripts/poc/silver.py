"""Silver conform: parse, DQ quarantine, dedup, PII tokenization."""

from __future__ import annotations

import hashlib
import hmac
import sqlite3

from poc.config import HDD_BASE_C, PII_SALT, SPIKE_KWH
from poc.parse import (
    building_id_from_meter,
    is_blank,
    normalize_email,
    normalize_utility,
    parse_date,
    parse_float,
    parse_hour_start,
    parse_month,
)
from poc.reference import CITY_ALIASES, building_name_aliases

CANONICAL_BUILDING_IDS = {
    "HEL-001",
    "HEL-002",
    "HEL-003",
    "HEL-004",
    "HEL-005",
    "HEL-006",
    "ESP-001",
    "ESP-002",
    "ESP-003",
    "ESP-004",
    "ESP-005",
    "VAN-001",
    "VAN-002",
    "VAN-003",
    "VAN-004",
}


def contact_token(email: str | None, name: str | None, phone: str | None) -> tuple[str | None, str]:
    normalised_email = normalize_email(email)
    if normalised_email:
        material = f"email:{normalised_email}"
        status = "TOKENIZED"
    elif not is_blank(name) and not is_blank(phone):
        material = f"namephone:{str(name).strip().lower()}|{str(phone).strip()}"
        status = "PARTIAL_TOKEN"
    else:
        return None, "QUARANTINED"
    digest = hmac.new(PII_SALT.encode("utf-8"), material.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest, status


def _quarantine(conn, source_system, record_id, reason, batch_id, ingested_at) -> None:
    conn.execute(
        """
        INSERT INTO silver_quarantine (source_system, source_record_id, reason_code, _batch_id, _ingested_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (source_system, record_id, reason, batch_id, ingested_at),
    )


def build_silver(conn: sqlite3.Connection, batch_id: str) -> dict[str, int]:
    ingested_at = conn.execute(
        "SELECT ingested_at FROM bronze_ingest_manifest WHERE batch_id = ? LIMIT 1",
        (batch_id,),
    ).fetchone()[0]
    aliases = building_name_aliases()
    stats = {"rows_in": 0, "rows_out": 0, "rows_quarantine": 0}

    energy_rows = conn.execute(
        "SELECT * FROM bronze_energy_iot WHERE _batch_id = ? ORDER BY bronze_row_id",
        (batch_id,),
    ).fetchall()
    stats["rows_in"] += len(energy_rows)
    seen_record_ids: set[str] = set()
    survivors: dict[tuple, dict] = {}
    for row in energy_rows:
        record_id = row["record_id"]
        if record_id in seen_record_ids:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_DUPLICATE_FULL_ROW", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        seen_record_ids.add(record_id)

        hour_start = parse_hour_start(row["timestamp"])
        if hour_start is None:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_BAD_TIMESTAMP", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue

        building_id = None if is_blank(row["building_id"]) else str(row["building_id"]).strip()
        if building_id not in CANONICAL_BUILDING_IDS:
            building_id = building_id_from_meter(row["meter_id"])
        if building_id not in CANONICAL_BUILDING_IDS:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_MISSING_BUILDING", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue

        consumption = parse_float(row["consumption_kwh"])
        if consumption is None:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_MISSING_VALUE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        if consumption < 0:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_NEGATIVE_CONSUMPTION", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        if consumption > SPIKE_KWH:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_SPIKE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue

        grain = (building_id, row["meter_id"], row["energy_type"], hour_start.isoformat())
        candidate = {
            "building_id": building_id,
            "meter_id": row["meter_id"],
            "energy_type": row["energy_type"],
            "hour_start_ts": hour_start.isoformat(),
            "consumption_kwh": consumption,
            "supplier": row["supplier"],
            "source_record_id": record_id,
        }
        previous = survivors.get(grain)
        if previous is None or str(record_id) > str(previous["source_record_id"]):
            if previous is not None:
                _quarantine(
                    conn,
                    "IOT_HELEN_FORTUM",
                    previous["source_record_id"],
                    "DQ_DUPLICATE_SUPERSEDED",
                    batch_id,
                    ingested_at,
                )
                stats["rows_quarantine"] += 1
            survivors[grain] = candidate
        else:
            _quarantine(conn, "IOT_HELEN_FORTUM", record_id, "DQ_DUPLICATE_SUPERSEDED", batch_id, ingested_at)
            stats["rows_quarantine"] += 1

    conn.executemany(
        """
        INSERT INTO silver_energy_hourly (
            building_id, meter_id, energy_type, hour_start_ts, consumption_kwh, supplier,
            source_record_id, dq_status, _source_system, _batch_id, _ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["building_id"],
                item["meter_id"],
                item["energy_type"],
                item["hour_start_ts"],
                item["consumption_kwh"],
                item["supplier"],
                item["source_record_id"],
                "OK",
                "IOT_HELEN_FORTUM",
                batch_id,
                ingested_at,
            )
            for item in survivors.values()
        ],
    )
    stats["silver_energy_hourly"] = len(survivors)

    invoice_rows = conn.execute(
        "SELECT * FROM bronze_erp_invoices WHERE _batch_id = ? ORDER BY bronze_row_id",
        (batch_id,),
    ).fetchall()
    stats["rows_in"] += len(invoice_rows)
    invoices: dict[str, dict] = {}
    for row in invoice_rows:
        invoice_id = row["invoice_id"]
        if invoice_id in invoices:
            _quarantine(conn, "ERP_FINANCE", invoice_id, "DQ_DUPLICATE_INVOICE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
        if is_blank(row["legal_entity_id"]):
            _quarantine(conn, "ERP_FINANCE", invoice_id, "DQ_MISSING_LEGAL_ENTITY", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            invoices.pop(invoice_id, None)
            continue
        amount = parse_float(row["amount_eur"])
        if amount is None:
            _quarantine(conn, "ERP_FINANCE", invoice_id, "DQ_MISSING_AMOUNT", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            invoices.pop(invoice_id, None)
            continue
        utility = normalize_utility(row["utility_type"])
        period_start = parse_date(row["period_start"])
        period_end = parse_date(row["period_end"])
        invoice_date = parse_date(row["invoice_date"]) or period_end
        if utility is None or period_start is None or period_end is None or invoice_date is None:
            _quarantine(conn, "ERP_FINANCE", invoice_id, "DQ_BAD_INVOICE_FIELDS", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            invoices.pop(invoice_id, None)
            continue
        invoices[invoice_id] = {
            "invoice_id": invoice_id,
            "legal_entity_id": str(row["legal_entity_id"]).strip(),
            "utility_type": utility,
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "invoice_date": invoice_date.isoformat(),
            "amount_eur": amount,
            "supplier": row["supplier"],
        }

    conn.executemany(
        """
        INSERT INTO silver_invoice (
            invoice_id, legal_entity_id, utility_type, period_start, period_end, invoice_date,
            amount_eur, supplier, _source_system, _batch_id, _ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["invoice_id"],
                item["legal_entity_id"],
                item["utility_type"],
                item["period_start"],
                item["period_end"],
                item["invoice_date"],
                item["amount_eur"],
                item["supplier"],
                "ERP_FINANCE",
                batch_id,
                ingested_at,
            )
            for item in invoices.values()
        ],
    )
    stats["silver_invoice"] = len(invoices)

    waste_rows = conn.execute(
        "SELECT * FROM bronze_waste_manual WHERE _batch_id = ? ORDER BY bronze_row_id",
        (batch_id,),
    ).fetchall()
    stats["rows_in"] += len(waste_rows)
    waste_survivors: dict[tuple, dict] = {}
    identity_rows: dict[str, tuple] = {}
    for idx, row in enumerate(waste_rows, start=1):
        record_id = f"WASTE-{idx:04d}"
        building_name = None if is_blank(row["building_name"]) else str(row["building_name"]).strip()
        building_id = aliases.get(building_name) if building_name else None
        if building_id is None:
            _quarantine(conn, "BUILDING_MANAGER_XLS", record_id, "DQ_UNRESOLVED_BUILDING", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        report_month = parse_month(row["report_month"])
        waste_kg = parse_float(row["waste_kg"])
        if report_month is None:
            _quarantine(conn, "BUILDING_MANAGER_XLS", record_id, "DQ_BAD_MONTH", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        if waste_kg is None:
            _quarantine(conn, "BUILDING_MANAGER_XLS", record_id, "DQ_MISSING_VALUE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        if waste_kg < 0:
            _quarantine(conn, "BUILDING_MANAGER_XLS", record_id, "DQ_NEGATIVE_WASTE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        token, status = contact_token(row["contact_email"], row["contact_full_name"], row["contact_phone"])
        if token is None:
            _quarantine(conn, "BUILDING_MANAGER_XLS", record_id, "DQ_PII_UNTOKENIZABLE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        identity_rows[token] = (
            token,
            row["contact_full_name"],
            row["contact_email"],
            row["contact_phone"],
            status,
            None,
            "BUILDING_MANAGER_XLS",
            batch_id,
            ingested_at,
        )
        grain = (building_id, report_month, row["waste_fraction"], row["tenant_company"])
        waste_survivors[grain] = {
            "building_id": building_id,
            "report_month": report_month,
            "waste_fraction": row["waste_fraction"],
            "tenant_company": row["tenant_company"],
            "contact_token": token,
            "waste_kg": waste_kg,
        }

    conn.executemany(
        """
        INSERT OR REPLACE INTO restricted_tenant_contact_identity (
            contact_token, contact_full_name, contact_email, contact_phone, pii_masking_status,
            lease_end_date, _source_system, _batch_id, _ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        list(identity_rows.values()),
    )
    conn.executemany(
        """
        INSERT INTO silver_waste_event (
            building_id, report_month, waste_fraction, tenant_company, contact_token, waste_kg,
            _source_system, _batch_id, _ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["building_id"],
                item["report_month"],
                item["waste_fraction"],
                item["tenant_company"],
                item["contact_token"],
                item["waste_kg"],
                "BUILDING_MANAGER_XLS",
                batch_id,
                ingested_at,
            )
            for item in waste_survivors.values()
        ],
    )
    stats["silver_waste_event"] = len(waste_survivors)
    stats["restricted_tenant_contact_identity"] = len(identity_rows)

    weather_rows = conn.execute(
        "SELECT * FROM bronze_fmi_weather WHERE _batch_id = ? ORDER BY bronze_row_id",
        (batch_id,),
    ).fetchall()
    stats["rows_in"] += len(weather_rows)
    weather_survivors: dict[tuple, dict] = {}
    for idx, row in enumerate(weather_rows, start=1):
        record_id = f"FMI-{idx:04d}"
        city_raw = "" if is_blank(row["city"]) else str(row["city"]).strip()
        canonical_city = CITY_ALIASES.get(city_raw)
        observation_date = parse_date(row["observation_date"])
        temp = parse_float(row["t_mean_c"])
        if canonical_city is None:
            _quarantine(conn, "FMI_OPEN_DATA", record_id, "DQ_UNKNOWN_CITY", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        if observation_date is None:
            _quarantine(conn, "FMI_OPEN_DATA", record_id, "DQ_BAD_DATE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        if temp is None:
            _quarantine(conn, "FMI_OPEN_DATA", record_id, "DQ_MISSING_VALUE", batch_id, ingested_at)
            stats["rows_quarantine"] += 1
            continue
        grain = (canonical_city, observation_date.isoformat())
        weather_survivors[grain] = {
            "canonical_city": canonical_city,
            "observation_date": observation_date.isoformat(),
            "t_mean_c": temp,
            "hdd_s17": max(0.0, HDD_BASE_C - temp),
            "fmi_station": row["station"],
        }

    conn.executemany(
        """
        INSERT INTO silver_weather_daily (
            canonical_city, observation_date, t_mean_c, hdd_s17, fmi_station,
            _source_system, _batch_id, _ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["canonical_city"],
                item["observation_date"],
                item["t_mean_c"],
                item["hdd_s17"],
                item["fmi_station"],
                "FMI_OPEN_DATA",
                batch_id,
                ingested_at,
            )
            for item in weather_survivors.values()
        ],
    )
    stats["silver_weather_daily"] = len(weather_survivors)
    stats["rows_out"] = (
        stats["silver_energy_hourly"]
        + stats["silver_invoice"]
        + stats["silver_waste_event"]
        + stats["silver_weather_daily"]
    )
    conn.commit()
    return stats
