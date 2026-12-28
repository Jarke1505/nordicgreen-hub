"""Data-quality checks for the PoC warehouse."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from poc.config import INVOICE_RECON_TOLERANCE

PII_COLUMNS = {"contact_full_name", "contact_email", "contact_phone", "manager_comment"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _record(conn, batch_id, name, status, expected, actual, details) -> dict:
    conn.execute(
        """
        INSERT INTO dq_check_result (batch_id, check_name, status, expected, actual, details, checked_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (batch_id, name, status, str(expected), str(actual), details, _now()),
    )
    return {
        "check_name": name,
        "status": status,
        "expected": expected,
        "actual": actual,
        "details": details,
    }


def run_dq(conn: sqlite3.Connection, batch_id: str) -> list[dict]:
    results = []

    bronze_energy = conn.execute(
        "SELECT COUNT(*) FROM bronze_energy_iot WHERE _batch_id = ?", (batch_id,)
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "bronze_energy_not_empty",
            "PASS" if bronze_energy > 0 else "FAIL",
            ">0",
            bronze_energy,
            "Bronze IoT landing must contain rows",
        )
    )

    gold_energy = conn.execute("SELECT COUNT(*) FROM gold_fact_energy_hourly").fetchone()[0]
    negative_energy = conn.execute(
        "SELECT COUNT(*) FROM gold_fact_energy_hourly WHERE consumption_kwh < 0"
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "gold_energy_non_negative",
            "PASS" if negative_energy == 0 and gold_energy > 0 else "FAIL",
            0,
            negative_energy,
            "Published hourly consumption must be >= 0",
        )
    )

    dup_energy = conn.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT building_sk, meter_id, energy_type, hour_start_ts, COUNT(*) AS n
            FROM gold_fact_energy_hourly
            GROUP BY building_sk, meter_id, energy_type, hour_start_ts
            HAVING n > 1
        )
        """
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "gold_energy_unique_grain",
            "PASS" if dup_energy == 0 else "FAIL",
            0,
            dup_energy,
            "One surviving reading per building, meter, energy type, hour",
        )
    )

    null_building = conn.execute(
        "SELECT COUNT(*) FROM gold_fact_energy_hourly WHERE building_sk IS NULL"
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "gold_energy_building_not_null",
            "PASS" if null_building == 0 else "FAIL",
            0,
            null_building,
            "Energy facts require building_sk",
        )
    )

    waste_neg = conn.execute(
        "SELECT COUNT(*) FROM gold_fact_waste_events WHERE waste_kg < 0"
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "gold_waste_non_negative",
            "PASS" if waste_neg == 0 else "FAIL",
            0,
            waste_neg,
            "Published waste_kg must be >= 0",
        )
    )

    weather_dup = conn.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT canonical_city, date_sk, COUNT(*) AS n
            FROM gold_fact_weather_daily
            GROUP BY canonical_city, date_sk
            HAVING n > 1
        )
        """
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "gold_weather_unique_city_day",
            "PASS" if weather_dup == 0 else "FAIL",
            0,
            weather_dup,
            "One weather row per canonical city and date",
        )
    )

    weight_breaks = conn.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT legal_entity_sk, utility_type, allocation_key_version, SUM(allocation_weight) AS w
            FROM gold_bridge_entity_building_allocation
            WHERE is_current = 1
            GROUP BY legal_entity_sk, utility_type, allocation_key_version
            HAVING ABS(w - 1.0) > 0.000001
        )
        """
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "allocation_weights_sum_to_one",
            "PASS" if weight_breaks == 0 else "FAIL",
            0,
            weight_breaks,
            "Approved weights must sum to 1.0 per entity and utility",
        )
    )

    recon_fail = 0
    recon_rows = conn.execute("SELECT * FROM gold_vw_invoice_reconciliation").fetchall()
    for row in recon_rows:
        if row["abs_variance_ratio"] is not None and row["abs_variance_ratio"] > INVOICE_RECON_TOLERANCE:
            recon_fail += 1
    results.append(
        _record(
            conn,
            batch_id,
            "invoice_reconciliation_within_1pct",
            "PASS" if recon_rows and recon_fail == 0 else "FAIL",
            f"<={INVOICE_RECON_TOLERANCE}",
            recon_fail,
            "Allocated cost must reconcile to legal-entity invoices",
        )
    )

    gold_tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'gold_%'"
        )
    ]
    pii_hits = []
    for table in gold_tables:
        columns = [info[1] for info in conn.execute(f"PRAGMA table_info({table})")]
        leaked = sorted(PII_COLUMNS.intersection(columns))
        if leaked:
            pii_hits.append(f"{table}:{','.join(leaked)}")
    results.append(
        _record(
            conn,
            batch_id,
            "gold_has_no_direct_pii_columns",
            "PASS" if not pii_hits else "FAIL",
            "no PII columns",
            ",".join(pii_hits) if pii_hits else "none",
            "Gold marts must not store tenant name, email, phone, or manager comments",
        )
    )

    silver_waste_cols = [info[1] for info in conn.execute("PRAGMA table_info(silver_waste_event)")]
    silver_pii = sorted(PII_COLUMNS.intersection(silver_waste_cols))
    results.append(
        _record(
            conn,
            batch_id,
            "silver_waste_has_no_direct_pii_columns",
            "PASS" if not silver_pii else "FAIL",
            "no PII columns",
            ",".join(silver_pii) if silver_pii else "none",
            "Silver waste keeps contact_token only",
        )
    )

    missing_lineage = conn.execute(
        """
        SELECT COUNT(*) FROM gold_fact_energy_hourly
        WHERE _source_system IS NULL OR _batch_id IS NULL OR _ingested_at IS NULL
           OR _transformation_version IS NULL
        """
    ).fetchone()[0]
    results.append(
        _record(
            conn,
            batch_id,
            "gold_energy_lineage_not_null",
            "PASS" if missing_lineage == 0 else "FAIL",
            0,
            missing_lineage,
            "Gold facts must carry lineage columns",
        )
    )

    conn.commit()
    return results
