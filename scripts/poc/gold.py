"""Gold star schema, allocation, and CSRD views."""

from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date, timedelta

from poc.config import TRANSFORMATION_VERSION, WEATHER_COVERAGE_MIN
from poc.reference import (
    ALLOCATION_KEY_VERSION,
    BUILDINGS,
    CITY_ALIASES,
    EMISSION_FACTORS,
    HDD_REFERENCE,
    LEGAL_ENTITIES,
    approved_allocation_rows,
    building_name_aliases,
    buildings_for_entity,
)

GOLD_TABLES = [
    "gold_fact_energy_hourly",
    "gold_fact_utility_invoices",
    "gold_fact_waste_events",
    "gold_fact_weather_daily",
    "gold_dim_tenant_contact_sanitized",
    "gold_bridge_entity_building_allocation",
    "gold_bridge_city_alias",
    "gold_bridge_building_name_alias",
    "gold_dim_emission_factor",
    "gold_dim_legal_entity",
    "gold_dim_building",
    "gold_dim_date",
]

VIEW_SQL = """
DROP VIEW IF EXISTS gold_vw_invoice_reconciliation;
DROP VIEW IF EXISTS gold_vw_energy_completeness;
DROP VIEW IF EXISTS gold_vw_csrd_building_month;

CREATE VIEW gold_vw_invoice_reconciliation AS
WITH invoice_level AS (
    SELECT
        e.legal_entity_id,
        substr(f.period_end, 1, 7) AS report_month,
        f.invoice_id,
        MAX(f.invoice_amount_eur) AS invoice_amount_eur,
        SUM(f.allocated_amount_eur) AS allocated_amount_eur
    FROM gold_fact_utility_invoices f
    JOIN gold_dim_legal_entity e ON e.legal_entity_sk = f.legal_entity_sk
    GROUP BY e.legal_entity_id, substr(f.period_end, 1, 7), f.invoice_id
)
SELECT
    legal_entity_id,
    report_month,
    ROUND(SUM(invoice_amount_eur), 2) AS invoice_amount_eur,
    ROUND(SUM(allocated_amount_eur), 2) AS allocated_amount_eur,
    ROUND(
        ABS(SUM(allocated_amount_eur) - SUM(invoice_amount_eur))
        / NULLIF(SUM(invoice_amount_eur), 0),
        6
    ) AS abs_variance_ratio
FROM invoice_level
GROUP BY legal_entity_id, report_month;

CREATE VIEW gold_vw_energy_completeness AS
SELECT
    b.building_id,
    substr(d.calendar_date, 1, 7) AS report_month,
    COUNT(*) AS observed_meter_hours,
    COUNT(DISTINCT f.meter_id) * CAST(strftime('%d', date(substr(d.calendar_date, 1, 7) || '-01', '+1 month', '-1 day')) AS INTEGER) * 24 AS expected_meter_hours
FROM gold_fact_energy_hourly f
JOIN gold_dim_building b ON b.building_sk = f.building_sk
JOIN gold_dim_date d ON d.date_sk = f.date_sk
GROUP BY b.building_id, substr(d.calendar_date, 1, 7);

CREATE VIEW gold_vw_csrd_building_month AS
WITH energy AS (
    SELECT
        b.building_id,
        b.building_name,
        b.canonical_city,
        b.gross_floor_area_m2,
        substr(d.calendar_date, 1, 7) AS report_month,
        SUM(CASE WHEN f.energy_type = 'electricity' THEN f.consumption_kwh ELSE 0 END) AS electricity_kwh,
        SUM(CASE WHEN f.energy_type = 'district_heating' THEN f.consumption_kwh ELSE 0 END) AS heating_kwh,
        SUM(f.consumption_kwh) AS gross_energy_kwh,
        SUM(COALESCE(f.scope2_kgco2e, 0)) AS scope2_kgco2e
    FROM gold_fact_energy_hourly f
    JOIN gold_dim_building b ON b.building_sk = f.building_sk
    JOIN gold_dim_date d ON d.date_sk = f.date_sk
    GROUP BY b.building_id, b.building_name, b.canonical_city, b.gross_floor_area_m2, substr(d.calendar_date, 1, 7)
),
weather AS (
    SELECT
        canonical_city,
        substr(d.calendar_date, 1, 7) AS report_month,
        SUM(w.hdd_s17) AS hdd_actual,
        COUNT(*) AS weather_days
    FROM gold_fact_weather_daily w
    JOIN gold_dim_date d ON d.date_sk = w.date_sk
    GROUP BY canonical_city, substr(d.calendar_date, 1, 7)
),
waste AS (
    SELECT b.building_id, f.report_month, SUM(f.waste_kg) AS waste_kg
    FROM gold_fact_waste_events f
    JOIN gold_dim_building b ON b.building_sk = f.building_sk
    GROUP BY b.building_id, f.report_month
),
cost AS (
    SELECT b.building_id, substr(f.period_end, 1, 7) AS report_month, SUM(f.allocated_amount_eur) AS allocated_cost_eur
    FROM gold_fact_utility_invoices f
    JOIN gold_dim_building b ON b.building_sk = f.building_sk
    GROUP BY b.building_id, substr(f.period_end, 1, 7)
)
SELECT
    energy.building_id,
    energy.building_name,
    energy.canonical_city,
    energy.report_month,
    ROUND(energy.electricity_kwh, 3) AS electricity_kwh,
    ROUND(energy.heating_kwh, 3) AS heating_kwh,
    ROUND(energy.gross_energy_kwh, 3) AS gross_energy_kwh,
    0.0 AS scope1_kgco2e,
    ROUND(energy.scope2_kgco2e, 3) AS scope2_kgco2e,
    weather.hdd_actual,
    CASE
        WHEN weather.weather_days IS NULL THEN NULL
        WHEN weather.weather_days * 1.0 / CAST(strftime('%d', date(energy.report_month || '-01', '+1 month', '-1 day')) AS INTEGER) < 0.95 THEN NULL
        WHEN weather.hdd_actual = 0 THEN energy.heating_kwh
        ELSE energy.heating_kwh * (
            CASE energy.canonical_city
                WHEN 'Helsinki' THEN CASE energy.report_month WHEN '2026-10' THEN 180.0 WHEN '2026-11' THEN 360.0 ELSE 480.0 END
                WHEN 'Espoo' THEN CASE energy.report_month WHEN '2026-10' THEN 185.0 WHEN '2026-11' THEN 365.0 ELSE 490.0 END
                ELSE CASE energy.report_month WHEN '2026-10' THEN 190.0 WHEN '2026-11' THEN 375.0 ELSE 500.0 END
            END
        ) / weather.hdd_actual
    END AS weather_normalized_heating_kwh,
    waste.waste_kg,
    cost.allocated_cost_eur,
    ROUND(energy.gross_energy_kwh / energy.gross_floor_area_m2, 4) AS energy_intensity_kwh_m2,
    ROUND((energy.scope2_kgco2e / 1000.0) / energy.gross_floor_area_m2, 6) AS scope2_intensity_t_m2
FROM energy
LEFT JOIN weather
    ON weather.canonical_city = energy.canonical_city
   AND weather.report_month = energy.report_month
LEFT JOIN waste
    ON waste.building_id = energy.building_id
   AND waste.report_month = energy.report_month
LEFT JOIN cost
    ON cost.building_id = energy.building_id
   AND cost.report_month = energy.report_month;
"""


def date_sk(value: str) -> int:
    return int(value.replace("-", "")[:8])


def month_end(report_month: str) -> str:
    year, month = map(int, report_month.split("-"))
    return date(year, month, monthrange(year, month)[1]).isoformat()


def _clear_gold(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DROP VIEW IF EXISTS gold_vw_invoice_reconciliation;
        DROP VIEW IF EXISTS gold_vw_energy_completeness;
        DROP VIEW IF EXISTS gold_vw_csrd_building_month;
        """
    )
    for table in GOLD_TABLES:
        conn.execute(f"DELETE FROM {table}")


def _load_dim_date(conn: sqlite3.Connection) -> None:
    start = date(2026, 1, 1)
    end = date(2027, 1, 31)
    rows = []
    current = start
    while current <= end:
        next_day = current + timedelta(days=1)
        rows.append(
            (
                int(current.strftime("%Y%m%d")),
                current.isoformat(),
                current.year,
                (current.month - 1) // 3 + 1,
                current.month,
                current.day,
                current.isoweekday(),
                1 if current.isoweekday() >= 6 else 0,
                1 if next_day.month != current.month else 0,
                current.replace(day=1).isoformat(),
            )
        )
        current = next_day
    conn.executemany(
        """
        INSERT INTO gold_dim_date (
            date_sk, calendar_date, year, quarter, month, day, day_of_week,
            is_weekend, is_month_end, month_start
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def build_gold(conn: sqlite3.Connection, batch_id: str) -> dict[str, int]:
    ingested_at = conn.execute(
        "SELECT ingested_at FROM bronze_ingest_manifest WHERE batch_id = ? LIMIT 1",
        (batch_id,),
    ).fetchone()[0]
    _clear_gold(conn)
    _load_dim_date(conn)

    building_sk = {}
    for idx, building in enumerate(BUILDINGS, start=1):
        building_sk[building["building_id"]] = idx
        conn.execute(
            """
            INSERT INTO gold_dim_building (
                building_sk, building_id, building_name, canonical_city, gross_floor_area_m2,
                heating_type, is_active, valid_from, valid_to, is_current,
                _source_system, _batch_id, _ingested_at
            ) VALUES (?, ?, ?, ?, ?, ?, 1, '2026-01-01', '9999-12-31', 1, ?, ?, ?)
            """,
            (
                idx,
                building["building_id"],
                building["building_name"],
                building["canonical_city"],
                building["gross_floor_area_m2"],
                building["heating_type"],
                "PROPERTY_MASTER",
                batch_id,
                ingested_at,
            ),
        )

    entity_sk = {}
    for idx, entity in enumerate(LEGAL_ENTITIES, start=1):
        entity_sk[entity["legal_entity_id"]] = idx
        conn.execute(
            """
            INSERT INTO gold_dim_legal_entity (
                legal_entity_sk, legal_entity_id, legal_entity_name, valid_from, valid_to, is_current,
                _source_system, _batch_id, _ingested_at
            ) VALUES (?, ?, ?, '2026-01-01', '9999-12-31', 1, ?, ?, ?)
            """,
            (idx, entity["legal_entity_id"], entity["legal_entity_name"], "ERP_FINANCE", batch_id, ingested_at),
        )

    factor_sk = {}
    for idx, factor in enumerate(EMISSION_FACTORS, start=1):
        factor_sk[factor["energy_type"]] = idx
        conn.execute(
            """
            INSERT INTO gold_dim_emission_factor (
                emission_factor_sk, energy_type, geography, scope, factor_kgco2e_per_kwh, factor_version,
                valid_from, valid_to, is_current, _source_system, _batch_id, _ingested_at
            ) VALUES (?, ?, ?, ?, ?, ?, '2026-01-01', '9999-12-31', 1, ?, ?, ?)
            """,
            (
                idx,
                factor["energy_type"],
                factor["geography"],
                factor["scope"],
                factor["factor_kgco2e_per_kwh"],
                factor["factor_version"],
                "EMISSION_FACTOR_REF",
                batch_id,
                ingested_at,
            ),
        )

    for alias, city in CITY_ALIASES.items():
        conn.execute(
            """
            INSERT INTO gold_bridge_city_alias (alias_value, canonical_city, _source_system, _batch_id, _ingested_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alias, city, "REFERENCE_DATA", batch_id, ingested_at),
        )
    for alias, building_id in building_name_aliases().items():
        conn.execute(
            """
            INSERT INTO gold_bridge_building_name_alias (alias_value, building_id, _source_system, _batch_id, _ingested_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (alias, building_id, "REFERENCE_DATA", batch_id, ingested_at),
        )

    allocation_rows = approved_allocation_rows()
    for idx, row in enumerate(allocation_rows, start=1):
        conn.execute(
            """
            INSERT INTO gold_bridge_entity_building_allocation (
                allocation_sk, legal_entity_sk, building_sk, utility_type, allocation_weight,
                allocation_method, allocation_key_version, valid_from, valid_to, is_current,
                _source_system, _batch_id, _ingested_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, '2026-01-01', '9999-12-31', 1, ?, ?, ?)
            """,
            (
                idx,
                entity_sk[row["legal_entity_id"]],
                building_sk[row["building_id"]],
                row["utility_type"],
                row["allocation_weight"],
                row["allocation_method"],
                row["allocation_key_version"],
                "REFERENCE_DATA",
                batch_id,
                ingested_at,
            ),
        )

    energy_rows = conn.execute(
        "SELECT * FROM silver_energy_hourly WHERE _batch_id = ?",
        (batch_id,),
    ).fetchall()
    energy_insert = []
    for idx, row in enumerate(energy_rows, start=1):
        factor = factor_sk.get(row["energy_type"])
        factor_value = next(
            (item["factor_kgco2e_per_kwh"] for item in EMISSION_FACTORS if item["energy_type"] == row["energy_type"]),
            None,
        )
        hour_date = row["hour_start_ts"][:10]
        energy_insert.append(
            (
                idx,
                building_sk[row["building_id"]],
                date_sk(hour_date),
                factor,
                row["meter_id"],
                row["energy_type"],
                row["hour_start_ts"],
                row["consumption_kwh"],
                None if factor_value is None else row["consumption_kwh"] * factor_value,
                row["supplier"],
                row["dq_status"],
                0,
                row["source_record_id"],
                row["_source_system"],
                batch_id,
                ingested_at,
                TRANSFORMATION_VERSION,
            )
        )
    conn.executemany(
        """
        INSERT INTO gold_fact_energy_hourly (
            energy_hourly_sk, building_sk, date_sk, emission_factor_sk, meter_id, energy_type,
            hour_start_ts, consumption_kwh, scope2_kgco2e, supplier, dq_status, is_estimated,
            source_record_id, _source_system, _batch_id, _ingested_at, _transformation_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        energy_insert,
    )

    weights_by_key: dict[tuple[str, str], list[dict]] = {}
    for row in allocation_rows:
        weights_by_key.setdefault((row["legal_entity_id"], row["utility_type"]), []).append(row)

    invoice_rows = conn.execute(
        "SELECT * FROM silver_invoice WHERE _batch_id = ?",
        (batch_id,),
    ).fetchall()
    invoice_insert = []
    invoice_sk = 1
    for invoice in invoice_rows:
        key = (invoice["legal_entity_id"], invoice["utility_type"])
        weights = weights_by_key.get(key)
        method = "APPROVED_WEIGHT"
        version = ALLOCATION_KEY_VERSION
        if not weights:
            owned = buildings_for_entity(invoice["legal_entity_id"])
            total_area = sum(b["gross_floor_area_m2"] for b in owned)
            if not owned or total_area == 0:
                continue
            weights = [
                {
                    "building_id": b["building_id"],
                    "allocation_weight": b["gross_floor_area_m2"] / total_area,
                    "allocation_method": "AREA_FALLBACK",
                    "allocation_key_version": "ALLOC-AREA-FALLBACK",
                }
                for b in owned
            ]
            method = "AREA_FALLBACK"
            version = "ALLOC-AREA-FALLBACK"
        allocated_so_far = 0.0
        for pos, weight_row in enumerate(weights):
            if pos == len(weights) - 1:
                allocated = round(invoice["amount_eur"] - allocated_so_far, 2)
            else:
                allocated = round(invoice["amount_eur"] * weight_row["allocation_weight"], 2)
                allocated_so_far += allocated
            invoice_insert.append(
                (
                    invoice_sk,
                    building_sk[weight_row["building_id"]],
                    entity_sk[invoice["legal_entity_id"]],
                    date_sk(invoice["invoice_date"]),
                    invoice["invoice_id"],
                    invoice["utility_type"],
                    invoice["period_start"],
                    invoice["period_end"],
                    invoice["amount_eur"],
                    allocated,
                    weight_row["allocation_weight"],
                    weight_row.get("allocation_method", method),
                    weight_row.get("allocation_key_version", version),
                    invoice["supplier"],
                    invoice["_source_system"],
                    batch_id,
                    ingested_at,
                    TRANSFORMATION_VERSION,
                )
            )
            invoice_sk += 1
    conn.executemany(
        """
        INSERT INTO gold_fact_utility_invoices (
            utility_invoice_sk, building_sk, legal_entity_sk, date_sk, invoice_id, utility_type,
            period_start, period_end, invoice_amount_eur, allocated_amount_eur, allocation_weight,
            allocation_method, allocation_key_version, supplier, _source_system, _batch_id,
            _ingested_at, _transformation_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        invoice_insert,
    )

    tenant_map = {}
    tenant_rows = conn.execute(
        """
        SELECT DISTINCT contact_token, tenant_company, building_id
        FROM silver_waste_event
        WHERE _batch_id = ? AND contact_token IS NOT NULL
        """,
        (batch_id,),
    ).fetchall()
    for idx, row in enumerate(tenant_rows, start=1):
        status = conn.execute(
            "SELECT pii_masking_status FROM restricted_tenant_contact_identity WHERE contact_token = ?",
            (row["contact_token"],),
        ).fetchone()
        tenant_map[(row["contact_token"], row["tenant_company"], row["building_id"])] = idx
        conn.execute(
            """
            INSERT INTO gold_dim_tenant_contact_sanitized (
                tenant_contact_sk, contact_token, tenant_company, building_sk, pii_masking_status,
                valid_from, valid_to, is_current, _source_system, _batch_id, _ingested_at
            ) VALUES (?, ?, ?, ?, ?, '2026-01-01', '9999-12-31', 1, ?, ?, ?)
            """,
            (
                idx,
                row["contact_token"],
                row["tenant_company"],
                building_sk[row["building_id"]],
                status["pii_masking_status"] if status else "TOKENIZED",
                "BUILDING_MANAGER_XLS",
                batch_id,
                ingested_at,
            ),
        )

    waste_rows = conn.execute(
        "SELECT * FROM silver_waste_event WHERE _batch_id = ?",
        (batch_id,),
    ).fetchall()
    waste_insert = []
    for idx, row in enumerate(waste_rows, start=1):
        tenant_sk = tenant_map.get((row["contact_token"], row["tenant_company"], row["building_id"]))
        waste_insert.append(
            (
                idx,
                building_sk[row["building_id"]],
                tenant_sk,
                date_sk(month_end(row["report_month"])),
                row["report_month"],
                row["waste_fraction"],
                row["waste_kg"],
                row["_source_system"],
                batch_id,
                ingested_at,
                TRANSFORMATION_VERSION,
            )
        )
    conn.executemany(
        """
        INSERT INTO gold_fact_waste_events (
            waste_event_sk, building_sk, tenant_contact_sk, date_sk, report_month, waste_fraction,
            waste_kg, _source_system, _batch_id, _ingested_at, _transformation_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        waste_insert,
    )

    weather_rows = conn.execute(
        "SELECT * FROM silver_weather_daily WHERE _batch_id = ?",
        (batch_id,),
    ).fetchall()
    weather_insert = []
    for idx, row in enumerate(weather_rows, start=1):
        weather_insert.append(
            (
                idx,
                date_sk(row["observation_date"]),
                row["canonical_city"],
                row["t_mean_c"],
                row["hdd_s17"],
                row["fmi_station"],
                row["_source_system"],
                batch_id,
                ingested_at,
                TRANSFORMATION_VERSION,
            )
        )
    conn.executemany(
        """
        INSERT INTO gold_fact_weather_daily (
            weather_daily_sk, date_sk, canonical_city, t_mean_c, hdd_s17, fmi_station,
            _source_system, _batch_id, _ingested_at, _transformation_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        weather_insert,
    )

    conn.executescript(VIEW_SQL)
    conn.commit()
    return {
        "gold_fact_energy_hourly": len(energy_insert),
        "gold_fact_utility_invoices": len(invoice_insert),
        "gold_fact_waste_events": len(waste_insert),
        "gold_fact_weather_daily": len(weather_insert),
        "rows_out": len(energy_insert) + len(invoice_insert) + len(waste_insert) + len(weather_insert),
    }
