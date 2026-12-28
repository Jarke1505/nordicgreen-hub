#!/usr/bin/env python3
"""Generate synthetic dirty source extracts for the NordicGreen Hub As-Is audit.

The files mimic four real source families for 15 buildings in Helsinki, Espoo,
and Vantaa over three months (2026-10-01 .. 2026-12-31):

- energy_iot_logs.json          hourly electricity and district heat, with gaps
- erp_utility_invoices.csv      utility invoices booked to legal entities
- waste_and_tenants_manual.csv  building-manager spreadsheet export with PII
- fmi_weather_daily.csv         daily mean outdoor temperature by city

All names, emails, and phone numbers are fictional. Seed is fixed so the
As-Is audit can be reproduced.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SEED = 42
START = date(2026, 10, 1)
END = date(2026, 12, 31)
TZ_FI = timezone(timedelta(hours=2))  # EET; DST ended 2026-10-25, kept simple for source dump

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

BUILDINGS = [
    {"building_id": "HEL-001", "name": "Kamppi Office Center", "city": "Helsinki", "supplier": "Helen", "area_m2": 12400, "base_el": 48.0, "base_heat": 62.0},
    {"building_id": "HEL-002", "name": "Ruoholahti Business Park", "city": "Helsinki", "supplier": "Helen", "area_m2": 18600, "base_el": 71.0, "base_heat": 88.0},
    {"building_id": "HEL-003", "name": "Pasila Tripla Annex", "city": "Helsinki", "supplier": "Helen", "area_m2": 9800, "base_el": 39.0, "base_heat": 51.0},
    {"building_id": "HEL-004", "name": "Kalasatama Hub", "city": "Helsinki", "supplier": "Helen", "area_m2": 15200, "base_el": 58.0, "base_heat": 74.0},
    {"building_id": "HEL-005", "name": "Toolo Commercial House", "city": "Helsinki", "supplier": "Helen", "area_m2": 7400, "base_el": 29.0, "base_heat": 41.0},
    {"building_id": "HEL-006", "name": "Herttoniemi Logistics", "city": "Helsinki", "supplier": "Helen", "area_m2": 22100, "base_el": 84.0, "base_heat": 69.0},
    {"building_id": "ESP-001", "name": "Keilaniemi Tower", "city": "Espoo", "supplier": "Fortum", "area_m2": 16800, "base_el": 66.0, "base_heat": 79.0},
    {"building_id": "ESP-002", "name": "Otaniemi Innovation", "city": "Espoo", "supplier": "Fortum", "area_m2": 11300, "base_el": 44.0, "base_heat": 57.0},
    {"building_id": "ESP-003", "name": "Leppavaara Galleria Office", "city": "Espoo", "supplier": "Fortum", "area_m2": 9100, "base_el": 36.0, "base_heat": 48.0},
    {"building_id": "ESP-004", "name": "Tapiola Center Wing", "city": "Espoo", "supplier": "Fortum", "area_m2": 8700, "base_el": 34.0, "base_heat": 46.0},
    {"building_id": "ESP-005", "name": "Matinkyla Business", "city": "Espoo", "supplier": "Fortum", "area_m2": 10500, "base_el": 41.0, "base_heat": 53.0},
    {"building_id": "VAN-001", "name": "Aviapolis Plaza", "city": "Vantaa", "supplier": "Fortum", "area_m2": 13900, "base_el": 54.0, "base_heat": 71.0},
    {"building_id": "VAN-002", "name": "Tikkurila Station Offices", "city": "Vantaa", "supplier": "Fortum", "area_m2": 7600, "base_el": 31.0, "base_heat": 42.0},
    {"building_id": "VAN-003", "name": "Jumbo Retail Park Office", "city": "Vantaa", "supplier": "Fortum", "area_m2": 19400, "base_el": 77.0, "base_heat": 83.0},
    {"building_id": "VAN-004", "name": "Myyrmaki Commercial", "city": "Vantaa", "supplier": "Fortum", "area_m2": 8200, "base_el": 33.0, "base_heat": 45.0},
]

# Four legal entities. Capital Holding owns a mixed subset; invoices never carry building_id.
LEGAL_ENTITIES = [
    {"legal_entity_id": "LE-1001", "legal_entity_name": "NordicGreen Helsinki Oy", "cities": ["Helsinki"]},
    {"legal_entity_id": "LE-1002", "legal_entity_name": "NordicGreen Espoo Oy", "cities": ["Espoo"]},
    {"legal_entity_id": "LE-1003", "legal_entity_name": "NordicGreen Vantaa Oy", "cities": ["Vantaa"]},
    {"legal_entity_id": "LE-2001", "legal_entity_name": "NordicGreen Capital Holding Oy", "cities": ["Helsinki", "Espoo", "Vantaa"]},
]

# Capital Holding invoices cover these buildings; city companies cover the rest.
CAPITAL_BUILDINGS = {"HEL-004", "HEL-006", "ESP-001", "VAN-001", "VAN-003"}

TENANT_CONTACTS = [
    ("Aino Laine", "aino.laine@vuokralainen.example", "+358 40 111 2201"),
    ("Mikko Korhonen", "mikko.korhonen@vuokralainen.example", "+358 50 222 3302"),
    ("Sanna Nieminen", "sanna.nieminen@vuokralainen.example", "+358 44 333 4403"),
    ("Jussi Makinen", "jussi.makinen@vuokralainen.example", "+358 45 444 5504"),
    ("Laura Heikkinen", "laura.heikkinen@vuokralainen.example", "+358 40 555 6605"),
    ("Olli Virtanen", "olli.virtanen@vuokralainen.example", "+358 50 666 7706"),
    ("Emilia Salo", "emilia.salo@vuokralainen.example", "+358 41 777 8807"),
    ("Antti Koskinen", "antti.koskinen@vuokralainen.example", "+358 46 888 9908"),
    ("Noora Jarvinen", "noora.jarvinen@vuokralainen.example", "+358 40 999 1109"),
    ("Ville Lehtonen", "ville.lehtonen@vuokralainen.example", "+358 50 101 2210"),
    ("Kaisa Hiltunen", "kaisa.hiltunen@vuokralainen.example", "+358 44 121 3311"),
    ("Pekka Aalto", "pekka.aalto@vuokralainen.example", "+358 45 141 4412"),
    ("Riikka Tuominen", "riikka.tuominen@vuokralainen.example", "+358 40 161 5513"),
    ("Henri Mattila", "henri.mattila@vuokralainen.example", "+358 50 181 6614"),
    ("Elina Rantanen", "elina.rantanen@vuokralainen.example", "+358 41 201 7715"),
]

TENANT_COMPANIES = [
    "Baltic Design Oy",
    "Suomi Analytics Ab",
    "Nordic Legal Partners",
    "Kide Software Oy",
    "Harbor Logistics Oy",
    "Aalto Campus Services",
    "Lumen Consulting Oy",
    "Vantaa Care Group",
    "Fjord Finance Oy",
    "Sisu Retail Oy",
    "Polar Insurance Ab",
    "Metro Facility Oy",
    "Aurora Media Oy",
    "Keha Engineering Oy",
    "Lakeland Foods Oy",
]

BUILDING_NAME_TYPOS = {
    "Kamppi Office Center": ["Kampi Office Center", "Kamppi Office Ctr", "kamppi office center"],
    "Ruoholahti Business Park": ["Ruoholahti Busines Park", "Ruoholahti BP"],
    "Pasila Tripla Annex": ["Pasila Tripla Anex", "Pasila Annex"],
    "Kalasatama Hub": ["Kalasatamma Hub", "Kalasatama hub"],
    "Toolo Commercial House": ["Töölö Commercial House", "Toolo Comm. House"],
    "Herttoniemi Logistics": ["Herttoniemi Logisitcs", "Herttoniemi Logistic"],
    "Keilaniemi Tower": ["Keilaniemi Towr", "Keilaniemi tower"],
    "Otaniemi Innovation": ["Otaniemi Inovasion", "Otaniemi Innov."],
    "Leppavaara Galleria Office": ["Leppävaara Galleria Office", "Leppavaara Galleria"],
    "Tapiola Center Wing": ["Tapiola Centre Wing", "Tapiola Ctr Wing"],
    "Matinkyla Business": ["Matinkylä Business", "Matinkyla Busines"],
    "Aviapolis Plaza": ["Aviapols Plaza", "Aviapolis plaza"],
    "Tikkurila Station Offices": ["Tikurila Station Offices", "Tikkurila Offices"],
    "Jumbo Retail Park Office": ["Jumbo Retail Office", "Jumbo Retail Prak Office"],
    "Myyrmaki Commercial": ["Myyrmäki Commercial", "Myyrmaki Comercial"],
}

WASTE_FRACTIONS = ["mixed", "bio", "cardboard", "paper", "glass", "metal", "energy_waste"]
MONTHS = ["2026-10", "2026-11", "2026-12"]


def daterange(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def hours_in_period():
    current = datetime(START.year, START.month, START.day, 0, 0, tzinfo=TZ_FI)
    last = datetime(END.year, END.month, END.day, 23, 0, tzinfo=TZ_FI)
    while current <= last:
        yield current
        current += timedelta(hours=1)


def seasonal_temp(day: date, city: str, rng: random.Random) -> float:
    """Simple autumn-to-winter curve for southern Finland, with city offsets."""
    day_index = (day - START).days
    # ~8 C in early October falling to ~-4 C by late December
    base = 8.0 - (12.0 * day_index / 91.0)
    city_offset = {"Helsinki": 0.4, "Espoo": 0.1, "Vantaa": -0.5}[city]
    noise = rng.gauss(0.0, 1.6)
    return round(base + city_offset + noise, 1)


def generate_weather(rng: random.Random) -> list[dict]:
    rows = []
    stations = {
        "Helsinki": " Kaisaniemi / 100971",
        "Espoo": "Tapiola / 101004",
        "Vantaa": "Helsinki-Vantaa airport / 100968",
    }
    missing_days = {
        ("Helsinki", date(2026, 11, 14)),
        ("Espoo", date(2026, 10, 22)),
        ("Vantaa", date(2026, 12, 3)),
        ("Vantaa", date(2026, 12, 4)),
    }
    city_labels = {
        "Helsinki": ["Helsinki", "Helsinki", "Helsinki", "HKI", "Helsingfors"],
        "Espoo": ["Espoo", "Espoo", "Espoo", "ESPOO"],
        "Vantaa": ["Vantaa", "Vantaa", "Vantaa", "Vanda"],
    }
    for day in daterange(START, END):
        for city in ("Helsinki", "Espoo", "Vantaa"):
            if (city, day) in missing_days:
                continue
            label = rng.choice(city_labels[city])
            temp = seasonal_temp(day, city, rng)
            date_value = day.isoformat()
            if rng.random() < 0.08:
                date_value = day.strftime("%d.%m.%Y")
            elif rng.random() < 0.05:
                date_value = day.strftime("%d/%m/%Y")
            rows.append(
                {
                    "observation_date": date_value,
                    "city": label,
                    "station": stations[city].strip(),
                    "t_mean_c": temp if rng.random() > 0.02 else "",
                    "source": "FMI open data",
                }
            )
    # Duplicate a handful of city-days
    for _ in range(4):
        rows.append(dict(rng.choice(rows)))
    rng.shuffle(rows)
    return rows


def generate_energy(rng: random.Random, weather_lookup: dict[tuple[str, date], float]) -> list[dict]:
    records = []
    seq = 1
    expected_slots = list(hours_in_period())

    for building in BUILDINGS:
        for meter_type, energy_type, base_key in (
            ("EL", "electricity", "base_el"),
            ("DH", "district_heating", "base_heat"),
        ):
            meter_id = f"MTR-{building['building_id']}-{meter_type}"
            for ts in expected_slots:
                # ~3.2% missing hours
                if rng.random() < 0.032:
                    continue

                hour = ts.hour
                weekday = ts.weekday()
                day = ts.date()
                temp = weather_lookup.get((building["city"], day), 2.0)

                occupancy = 1.0 if weekday < 5 and 7 <= hour <= 18 else 0.45
                if energy_type == "electricity":
                    value = building[base_key] * occupancy * rng.uniform(0.88, 1.12)
                else:
                    heat_factor = max(0.25, (17.0 - temp) / 17.0)
                    value = building[base_key] * heat_factor * rng.uniform(0.90, 1.10)

                consumption = round(value, 3)
                quality = "OK"
                building_id = building["building_id"]
                building_name = building["name"]
                timestamp = ts.isoformat()

                roll = rng.random()
                if roll < 0.006:
                    consumption = round(-abs(consumption) * rng.uniform(0.2, 1.0), 3)
                    quality = "ANOMALY_NEGATIVE"
                elif roll < 0.010:
                    consumption = round(consumption * rng.uniform(8.0, 18.0), 3)
                    quality = "ANOMALY_SPIKE"
                elif roll < 0.016:
                    consumption = None
                    quality = "MISSING_VALUE"
                elif roll < 0.020:
                    building_id = ""
                    quality = "MISSING_BUILDING"
                elif roll < 0.024:
                    timestamp = ts.strftime("%d.%m.%Y %H:%M")
                    quality = "ALT_TIMESTAMP"
                elif roll < 0.027:
                    building_name = rng.choice(BUILDING_NAME_TYPOS[building["name"]])

                records.append(
                    {
                        "record_id": f"IOT-{seq:07d}",
                        "building_id": building_id,
                        "building_name": building_name,
                        "city": building["city"],
                        "meter_id": meter_id,
                        "energy_type": energy_type,
                        "timestamp": timestamp,
                        "consumption_kwh": consumption,
                        "unit": "kWh",
                        "supplier": building["supplier"],
                        "quality_flag": quality,
                    }
                )
                seq += 1

    # Exact duplicate payloads with a new record_id (late re-delivery)
    duplicate_count = max(1, int(len(records) * 0.012))
    for _ in range(duplicate_count):
        clone = dict(rng.choice(records))
        clone["record_id"] = f"IOT-{seq:07d}"
        clone["quality_flag"] = "REDELIVERED"
        records.append(clone)
        seq += 1

    # Full-row duplicates (same record_id) as a broken export
    for _ in range(18):
        records.append(dict(rng.choice(records)))

    rng.shuffle(records)
    return records


def invoice_date_formats(d: date, rng: random.Random) -> str:
    style = rng.choice(["iso", "fi", "slash", "text", "compact"])
    if style == "iso":
        return d.isoformat()
    if style == "fi":
        return d.strftime("%d.%m.%Y")
    if style == "slash":
        return d.strftime("%d/%m/%Y")
    if style == "text":
        return d.strftime("%d %b %Y")
    return d.strftime("%Y%m%d")


def buildings_for_entity(entity: dict) -> list[dict]:
    if entity["legal_entity_id"] == "LE-2001":
        return [b for b in BUILDINGS if b["building_id"] in CAPITAL_BUILDINGS]
    return [
        b
        for b in BUILDINGS
        if b["city"] in entity["cities"] and b["building_id"] not in CAPITAL_BUILDINGS
    ]


def generate_invoices(rng: random.Random) -> list[dict]:
    rows = []
    invoice_seq = 1
    utilities = [
        ("electricity", 0.14),
        ("district_heating", 0.09),
        ("water", 3.40),
    ]

    for entity in LEGAL_ENTITIES:
        owned = buildings_for_entity(entity)
        area = sum(b["area_m2"] for b in owned)
        for month_start in (date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)):
            if month_start.month == 12:
                month_end = date(2026, 12, 31)
            else:
                month_end = date(month_start.year, month_start.month + 1, 1) - timedelta(days=1)
            invoice_date = month_end + timedelta(days=rng.randint(4, 12))
            for utility, unit_price in utilities:
                supplier = "Helen" if entity["legal_entity_id"] == "LE-1001" else "Fortum"
                if entity["legal_entity_id"] == "LE-2001":
                    supplier = rng.choice(["Helen", "Fortum"])
                if utility == "water":
                    supplier = {"Helsinki": "HSY", "Espoo": "HSY", "Vantaa": "HSY"}.get(
                        owned[0]["city"], "HSY"
                    )
                    qty = round(area * rng.uniform(0.018, 0.028), 1)
                    amount = round(qty * unit_price, 2)
                    uom = "m3"
                elif utility == "electricity":
                    qty = round(area * rng.uniform(4.8, 6.4), 1)
                    amount = round(qty * unit_price, 2)
                    uom = "kWh"
                else:
                    qty = round(area * rng.uniform(6.5, 9.5), 1)
                    amount = round(qty * unit_price, 2)
                    uom = "kWh"

                row = {
                    "invoice_id": f"INV-2026-{invoice_seq:04d}",
                    "legal_entity_id": entity["legal_entity_id"],
                    "legal_entity_name": entity["legal_entity_name"],
                    "supplier": supplier,
                    "utility_type": utility,
                    "period_start": invoice_date_formats(month_start, rng),
                    "period_end": invoice_date_formats(month_end, rng),
                    "invoice_date": invoice_date_formats(invoice_date, rng),
                    "quantity": qty,
                    "uom": uom,
                    "amount_eur": amount,
                    "vat_eur": round(amount * 0.255, 2),
                    "currency": "EUR",
                    "cost_center": f"CC-{entity['legal_entity_id'][-4:]}",
                    "building_id": "",
                    "notes": "",
                }

                # Dirty fields
                dirt = rng.random()
                if dirt < 0.08:
                    row["amount_eur"] = ""
                elif dirt < 0.12:
                    row["invoice_date"] = ""
                elif dirt < 0.16:
                    row["legal_entity_id"] = ""
                elif dirt < 0.19:
                    row["utility_type"] = utility.replace("_", " ").title()
                elif dirt < 0.22:
                    row["amount_eur"] = f"{amount:.2f}".replace(".", ",")
                elif dirt < 0.25:
                    row["notes"] = "manual correction pending"
                elif dirt < 0.27:
                    row["currency"] = ""

                rows.append(row)
                invoice_seq += 1

    # Duplicate invoice lines
    for _ in range(5):
        rows.append(dict(rng.choice(rows)))

    # One credit note with negative amount
    credit = dict(rows[3])
    credit["invoice_id"] = f"INV-2026-{invoice_seq:04d}"
    credit["amount_eur"] = -412.50
    credit["notes"] = "credit note"
    rows.append(credit)

    rng.shuffle(rows)
    return rows


def generate_waste_and_tenants(rng: random.Random) -> list[dict]:
    rows = []
    for idx, building in enumerate(BUILDINGS):
        contact = TENANT_CONTACTS[idx]
        company = TENANT_COMPANIES[idx]
        extra_contact = TENANT_CONTACTS[(idx + 5) % len(TENANT_CONTACTS)]
        extra_company = TENANT_COMPANIES[(idx + 7) % len(TENANT_COMPANIES)]

        for month in MONTHS:
            name = building["name"]
            if rng.random() < 0.35:
                name = rng.choice(BUILDING_NAME_TYPOS[building["name"]])
            city = building["city"]
            if rng.random() < 0.12:
                city = city.lower()
            elif rng.random() < 0.08:
                city = {"Helsinki": "HKI", "Espoo": "Espo", "Vantaa": "Vantaa "}[building["city"]]

            for fraction in rng.sample(WASTE_FRACTIONS, k=rng.randint(3, 5)):
                waste_kg = round(building["area_m2"] * rng.uniform(0.012, 0.045), 1)
                leased = round(building["area_m2"] * rng.uniform(0.35, 0.55), 0)
                row = {
                    "building_name": name,
                    "city": city,
                    "report_month": month if rng.random() > 0.1 else month.replace("-", "/"),
                    "waste_fraction": fraction,
                    "waste_kg": waste_kg,
                    "tenant_company": company,
                    "contact_full_name": contact[0],
                    "contact_email": contact[1],
                    "contact_phone": contact[2],
                    "leased_area_m2": leased,
                    "manager_comment": "",
                }
                dirt = rng.random()
                if dirt < 0.07:
                    row["waste_kg"] = ""
                elif dirt < 0.10:
                    row["waste_kg"] = f"{waste_kg:.1f}".replace(".", ",")
                elif dirt < 0.13:
                    row["building_name"] = ""
                elif dirt < 0.16:
                    row["contact_email"] = contact[1].replace("@", " at ")
                elif dirt < 0.18:
                    row["manager_comment"] = "check with isännöitsijä"
                elif dirt < 0.20:
                    row["waste_kg"] = -abs(waste_kg)
                rows.append(row)

            # Second tenant on the same building-month, sometimes
            if rng.random() < 0.55:
                rows.append(
                    {
                        "building_name": building["name"] if rng.random() > 0.3 else rng.choice(BUILDING_NAME_TYPOS[building["name"]]),
                        "city": building["city"],
                        "report_month": month,
                        "waste_fraction": "mixed",
                        "waste_kg": round(building["area_m2"] * rng.uniform(0.008, 0.02), 1),
                        "tenant_company": extra_company,
                        "contact_full_name": extra_contact[0],
                        "contact_email": extra_contact[1],
                        "contact_phone": extra_contact[2],
                        "leased_area_m2": round(building["area_m2"] * rng.uniform(0.20, 0.40), 0),
                        "manager_comment": "second tenant row",
                    }
                )

    # Exact duplicate rows from copy-paste in Excel
    for _ in range(22):
        rows.append(dict(rng.choice(rows)))

    rng.shuffle(rows)
    return rows


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    rng = random.Random(SEED)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    weather_rows = generate_weather(rng)
    weather_lookup: dict[tuple[str, date], float] = {}
    for row in weather_rows:
        raw_date = str(row["observation_date"])
        parsed = None
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
            try:
                parsed = datetime.strptime(raw_date, fmt).date()
                break
            except ValueError:
                continue
        city = str(row["city"]).strip()
        city_norm = {"HKI": "Helsinki", "Helsingfors": "Helsinki", "ESPOO": "Espoo", "Vanda": "Vantaa"}.get(city, city)
        if parsed and row["t_mean_c"] != "" and city_norm in {"Helsinki", "Espoo", "Vantaa"}:
            weather_lookup[(city_norm, parsed)] = float(row["t_mean_c"])

    energy_rows = generate_energy(rng, weather_lookup)
    invoice_rows = generate_invoices(rng)
    waste_rows = generate_waste_and_tenants(rng)

    energy_path = RAW_DIR / "energy_iot_logs.json"
    with energy_path.open("w", encoding="utf-8") as handle:
        json.dump(energy_rows, handle, ensure_ascii=False, indent=2)

    write_csv(
        RAW_DIR / "erp_utility_invoices.csv",
        invoice_rows,
        [
            "invoice_id",
            "legal_entity_id",
            "legal_entity_name",
            "supplier",
            "utility_type",
            "period_start",
            "period_end",
            "invoice_date",
            "quantity",
            "uom",
            "amount_eur",
            "vat_eur",
            "currency",
            "cost_center",
            "building_id",
            "notes",
        ],
    )
    write_csv(
        RAW_DIR / "waste_and_tenants_manual.csv",
        waste_rows,
        [
            "building_name",
            "city",
            "report_month",
            "waste_fraction",
            "waste_kg",
            "tenant_company",
            "contact_full_name",
            "contact_email",
            "contact_phone",
            "leased_area_m2",
            "manager_comment",
        ],
    )
    write_csv(
        RAW_DIR / "fmi_weather_daily.csv",
        weather_rows,
        ["observation_date", "city", "station", "t_mean_c", "source"],
    )

    print(f"Wrote dirty source extracts to {RAW_DIR}")
    print(f"  energy_iot_logs.json          {len(energy_rows):>7} records")
    print(f"  erp_utility_invoices.csv      {len(invoice_rows):>7} rows")
    print(f"  waste_and_tenants_manual.csv  {len(waste_rows):>7} rows")
    print(f"  fmi_weather_daily.csv         {len(weather_rows):>7} rows")


if __name__ == "__main__":
    main()
