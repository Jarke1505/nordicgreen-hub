#!/usr/bin/env python3
"""Profile NordicGreen Hub raw extracts for the As-Is data quality audit.

Reads the four source files in data/raw/ and prints:
- row and column counts
- null percentages on key fields
- duplicate counts
- anomalies: negative consumption, inconsistent building names, PII presence
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

CANONICAL_BUILDINGS = {
    "Kamppi Office Center",
    "Ruoholahti Business Park",
    "Pasila Tripla Annex",
    "Kalasatama Hub",
    "Toolo Commercial House",
    "Herttoniemi Logistics",
    "Keilaniemi Tower",
    "Otaniemi Innovation",
    "Leppavaara Galleria Office",
    "Tapiola Center Wing",
    "Matinkyla Business",
    "Aviapolis Plaza",
    "Tikkurila Station Offices",
    "Jumbo Retail Park Office",
    "Myyrmaki Commercial",
}

CANONICAL_CITIES = {"Helsinki", "Espoo", "Vantaa"}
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

EMAIL_RE = re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.IGNORECASE)
PHONE_RE = re.compile(r"\+358[\s\-]?\d")
PII_COLUMN_HINTS = {
    "contact_full_name",
    "contact_email",
    "contact_phone",
    "email",
    "phone",
    "full_name",
    "hetu",
    "ssn",
}

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%Y%m%d",
    "%d %b %Y",
    "%Y-%m-%dT%H:%M:%S%z",
    "%d.%m.%Y %H:%M",
)


def is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    text = str(value).strip()
    return text == "" or text.lower() in {"nan", "none", "null"}


def null_pct(series: pd.Series) -> float:
    if len(series) == 0:
        return 0.0
    blanks = series.map(is_blank).sum()
    return 100.0 * blanks / len(series)


def parse_date(value) -> datetime | None:
    if is_blank(value):
        return None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def detect_date_formats(series: pd.Series) -> Counter:
    counts: Counter = Counter()
    for value in series:
        if is_blank(value):
            counts["<blank>"] += 1
            continue
        text = str(value).strip()
        matched = "unparsed"
        for fmt in DATE_FORMATS:
            try:
                datetime.strptime(text, fmt)
                matched = fmt
                break
            except ValueError:
                continue
        else:
            try:
                datetime.fromisoformat(text)
                matched = "isoformat"
            except ValueError:
                matched = "unparsed"
        counts[matched] += 1
    return counts


def to_float(value):
    if is_blank(value):
        return None
    text = str(value).strip().replace(" ", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def print_header(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def print_nulls(df: pd.DataFrame, columns: list[str]) -> None:
    print("Null / blank percentage on key fields:")
    for col in columns:
        if col not in df.columns:
            print(f"  {col:<24} COLUMN MISSING")
            continue
        print(f"  {col:<24} {null_pct(df[col]):6.2f}%  ({int(df[col].map(is_blank).sum())} of {len(df)})")


def profile_energy(path: Path) -> dict:
    print_header(f"SOURCE: {path.name}")
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    df = pd.DataFrame(payload)
    print(f"Rows: {len(df)}")
    print(f"Columns: {len(df.columns)}")
    print(f"Column list: {', '.join(df.columns)}")

    key_fields = [
        "record_id",
        "building_id",
        "building_name",
        "meter_id",
        "energy_type",
        "timestamp",
        "consumption_kwh",
        "supplier",
    ]
    print_nulls(df, key_fields)

    full_dupes = int(df.duplicated().sum())
    id_dupes = int(df.duplicated(subset=["record_id"]).sum()) if "record_id" in df.columns else 0
    grain_cols = ["building_id", "meter_id", "energy_type", "timestamp"]
    grain_dupes = int(df.duplicated(subset=grain_cols).sum())
    print("Duplicates:")
    print(f"  full-row duplicates:                 {full_dupes}")
    print(f"  duplicate record_id:                 {id_dupes}")
    print(f"  duplicate meter-hour grain:          {grain_dupes}")

    consumption = df["consumption_kwh"].map(to_float)
    negative = int((consumption < 0).sum())
    spikes = int((consumption > 500).sum())
    unparsed_ts = int(df["timestamp"].map(lambda v: parse_date(v) is None and not is_blank(v)).sum())
    alt_ts = int(df["timestamp"].map(lambda v: isinstance(v, str) and "T" not in v and not is_blank(v)).sum())
    blank_building = int(df["building_id"].map(is_blank).sum())
    unknown_ids = sorted(
        {
            str(v).strip()
            for v in df["building_id"]
            if not is_blank(v) and str(v).strip() not in CANONICAL_BUILDING_IDS
        }
    )
    name_values = [str(v).strip() for v in df["building_name"] if not is_blank(v)]
    inconsistent_names = sorted({n for n in name_values if n not in CANONICAL_BUILDINGS})

    # Expected hourly coverage: 15 buildings * 2 meters * 92 days * 24 hours
    expected_hours = 15 * 2 * 92 * 24
    parsed_ok = df[
        df["building_id"].map(lambda v: not is_blank(v) and str(v).strip() in CANONICAL_BUILDING_IDS)
        & df["timestamp"].map(lambda v: parse_date(v) is not None)
        & df["meter_id"].map(lambda v: not is_blank(v))
    ].copy()
    parsed_ok["ts_norm"] = parsed_ok["timestamp"].map(lambda v: parse_date(v).replace(tzinfo=None, minute=0, second=0, microsecond=0))
    observed_grain = parsed_ok.drop_duplicates(subset=["building_id", "meter_id", "ts_norm"])
    missing_hours = expected_hours - len(observed_grain)

    print("Anomalies:")
    print(f"  negative consumption_kwh:            {negative}")
    print(f"  spike consumption_kwh > 500:         {spikes}")
    print(f"  unparsed timestamps:                 {unparsed_ts}")
    print(f"  non-ISO timestamps:                  {alt_ts}")
    print(f"  blank building_id:                   {blank_building}")
    print(f"  unknown building_id values:          {unknown_ids or 'none'}")
    print(f"  inconsistent building_name values:   {len(inconsistent_names)}")
    if inconsistent_names:
        print(f"    examples: {', '.join(inconsistent_names[:12])}")
    print(f"  expected meter-hours (15 x 2 x 92 x 24): {expected_hours}")
    print(f"  distinct valid meter-hours observed:     {len(observed_grain)}")
    print(f"  missing meter-hours vs expected:         {missing_hours}")
    print(f"  timestamp formats: {dict(detect_date_formats(df['timestamp']))}")
    print("  PII columns: none expected in IoT feed")

    return {
        "rows": len(df),
        "columns": len(df.columns),
        "full_dupes": full_dupes,
        "grain_dupes": grain_dupes,
        "negative": negative,
        "spikes": spikes,
        "missing_hours": missing_hours,
        "expected_hours": expected_hours,
        "observed_hours": len(observed_grain),
        "blank_building": blank_building,
        "null_consumption_pct": null_pct(df["consumption_kwh"]),
        "null_building_pct": null_pct(df["building_id"]),
        "null_timestamp_pct": null_pct(df["timestamp"]),
        "inconsistent_names": inconsistent_names,
        "alt_ts": alt_ts,
    }


def profile_invoices(path: Path) -> dict:
    print_header(f"SOURCE: {path.name}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    print(f"Rows: {len(df)}")
    print(f"Columns: {len(df.columns)}")
    print(f"Column list: {', '.join(df.columns)}")

    key_fields = [
        "invoice_id",
        "legal_entity_id",
        "legal_entity_name",
        "supplier",
        "utility_type",
        "invoice_date",
        "amount_eur",
        "currency",
        "building_id",
    ]
    print_nulls(df, key_fields)

    full_dupes = int(df.duplicated().sum())
    id_dupes = int(df.duplicated(subset=["invoice_id"]).sum())
    print("Duplicates:")
    print(f"  full-row duplicates:                 {full_dupes}")
    print(f"  duplicate invoice_id:                {id_dupes}")

    amounts = df["amount_eur"].map(to_float)
    negative = int((amounts < 0).sum())
    unparsed_amount = int(df["amount_eur"].map(lambda v: (not is_blank(v)) and to_float(v) is None).sum())
    comma_decimals = int(df["amount_eur"].map(lambda v: isinstance(v, str) and "," in v).sum())
    blank_building = int(df["building_id"].map(is_blank).sum())
    entities = sorted({str(v).strip() for v in df["legal_entity_id"] if not is_blank(v)})
    utility_values = sorted({str(v).strip() for v in df["utility_type"] if not is_blank(v)})

    print("Anomalies:")
    print(f"  negative amount_eur:                 {negative}")
    print(f"  unparsed amount_eur:                 {unparsed_amount}")
    print(f"  comma-decimal amount_eur:            {comma_decimals}")
    print(f"  blank building_id:                   {blank_building} of {len(df)} ({null_pct(df['building_id']):.2f}%)")
    print(f"  distinct legal_entity_id:            {entities}")
    print(f"  utility_type values:                 {utility_values}")
    print(f"  invoice_date formats:                {dict(detect_date_formats(df['invoice_date']))}")
    print(f"  period_start formats:                {dict(detect_date_formats(df['period_start']))}")
    print("  PII columns: none expected in ERP invoice extract")
    print("  mapping legal_entity_id -> building_id: NOT PRESENT in source")

    return {
        "rows": len(df),
        "columns": len(df.columns),
        "full_dupes": full_dupes,
        "id_dupes": id_dupes,
        "negative": negative,
        "blank_building": blank_building,
        "blank_building_pct": null_pct(df["building_id"]),
        "null_amount_pct": null_pct(df["amount_eur"]),
        "null_invoice_date_pct": null_pct(df["invoice_date"]),
        "null_entity_pct": null_pct(df["legal_entity_id"]),
        "null_currency_pct": null_pct(df["currency"]),
        "entities": entities,
        "invoice_date_formats": dict(detect_date_formats(df["invoice_date"])),
        "comma_decimals": comma_decimals,
        "utility_values": utility_values,
    }


def profile_waste(path: Path) -> dict:
    print_header(f"SOURCE: {path.name}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    print(f"Rows: {len(df)}")
    print(f"Columns: {len(df.columns)}")
    print(f"Column list: {', '.join(df.columns)}")

    key_fields = [
        "building_name",
        "city",
        "report_month",
        "waste_fraction",
        "waste_kg",
        "tenant_company",
        "contact_full_name",
        "contact_email",
        "contact_phone",
    ]
    print_nulls(df, key_fields)

    full_dupes = int(df.duplicated().sum())
    business_dupes = int(
        df.duplicated(subset=["building_name", "report_month", "waste_fraction", "tenant_company"]).sum()
    )
    print("Duplicates:")
    print(f"  full-row duplicates:                 {full_dupes}")
    print(f"  duplicate building-month-fraction-tenant: {business_dupes}")

    waste = df["waste_kg"].map(to_float)
    negative = int((waste < 0).sum())
    comma_decimals = int(df["waste_kg"].map(lambda v: isinstance(v, str) and "," in str(v)).sum())
    names = [str(v).strip() for v in df["building_name"] if not is_blank(v)]
    inconsistent_names = sorted({n for n in names if n not in CANONICAL_BUILDINGS})
    cities = sorted({str(v) for v in df["city"] if not is_blank(v)})
    inconsistent_cities = sorted({c for c in cities if c.strip() not in CANONICAL_CITIES})

    pii_columns = [c for c in df.columns if c.lower() in PII_COLUMN_HINTS]
    email_hits = int(df["contact_email"].map(lambda v: bool(EMAIL_RE.search(str(v)))).sum()) if "contact_email" in df.columns else 0
    phone_hits = int(df["contact_phone"].map(lambda v: bool(PHONE_RE.search(str(v)))).sum()) if "contact_phone" in df.columns else 0
    name_hits = int((~df["contact_full_name"].map(is_blank)).sum()) if "contact_full_name" in df.columns else 0
    distinct_emails = sorted({str(v).strip() for v in df["contact_email"] if EMAIL_RE.search(str(v))})
    distinct_names = sorted({str(v).strip() for v in df["contact_full_name"] if not is_blank(v)})

    print("Anomalies:")
    print(f"  negative waste_kg:                   {negative}")
    print(f"  comma-decimal waste_kg:              {comma_decimals}")
    print(f"  distinct building_name values:       {len(set(names))}")
    print(f"  inconsistent building_name values:   {len(inconsistent_names)}")
    if inconsistent_names:
        print(f"    examples: {', '.join(inconsistent_names[:15])}")
    print(f"  city values observed:                {cities}")
    print(f"  inconsistent city values:            {inconsistent_cities or 'none'}")
    print(f"  report_month formats:                {dict(detect_date_formats(df['report_month'].map(lambda v: v + '-01' if isinstance(v, str) and len(v) == 7 and v[4] in '-/' else v)))}")
    print("PII:")
    print(f"  PII columns present:                 {pii_columns}")
    print(f"  rows with contact_full_name:         {name_hits}")
    print(f"  rows with email-like contact_email:  {email_hits}")
    print(f"  rows with +358 phone:                {phone_hits}")
    print(f"  distinct contact names:              {len(distinct_names)}")
    print(f"  distinct contact emails:             {len(distinct_emails)}")

    return {
        "rows": len(df),
        "columns": len(df.columns),
        "full_dupes": full_dupes,
        "business_dupes": business_dupes,
        "negative": negative,
        "null_waste_pct": null_pct(df["waste_kg"]),
        "null_building_pct": null_pct(df["building_name"]),
        "null_email_pct": null_pct(df["contact_email"]),
        "inconsistent_names": inconsistent_names,
        "distinct_names_count": len(set(names)),
        "inconsistent_cities": inconsistent_cities,
        "pii_columns": pii_columns,
        "email_hits": email_hits,
        "phone_hits": phone_hits,
        "name_hits": name_hits,
        "distinct_emails": len(distinct_emails),
        "distinct_contact_names": len(distinct_names),
        "comma_decimals": comma_decimals,
    }


def profile_weather(path: Path) -> dict:
    print_header(f"SOURCE: {path.name}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    print(f"Rows: {len(df)}")
    print(f"Columns: {len(df.columns)}")
    print(f"Column list: {', '.join(df.columns)}")

    key_fields = ["observation_date", "city", "station", "t_mean_c", "source"]
    print_nulls(df, key_fields)

    full_dupes = int(df.duplicated().sum())
    print("Duplicates:")
    print(f"  full-row duplicates:                 {full_dupes}")

    temps = df["t_mean_c"].map(to_float)
    missing_temp = int(temps.isna().sum())
    cities = sorted({str(v) for v in df["city"] if not is_blank(v)})
    inconsistent_cities = sorted({c for c in cities if c.strip() not in CANONICAL_CITIES})
    expected_days = 92 * 3
    parsed_dates = df["observation_date"].map(parse_date)
    valid = df[parsed_dates.notna() & df["t_mean_c"].map(lambda v: to_float(v) is not None)].copy()
    valid["date_norm"] = valid["observation_date"].map(lambda v: parse_date(v).date())
    valid["city_norm"] = valid["city"].map(
        lambda v: {"HKI": "Helsinki", "Helsingfors": "Helsinki", "ESPOO": "Espoo", "Vanda": "Vantaa"}.get(
            str(v).strip(), str(v).strip()
        )
    )
    observed = valid.drop_duplicates(subset=["date_norm", "city_norm"])
    missing_city_days = expected_days - len(observed)

    print("Anomalies:")
    print(f"  missing / unparsed t_mean_c:         {missing_temp}")
    print(f"  city values observed:                {cities}")
    print(f"  inconsistent city values:            {inconsistent_cities or 'none'}")
    print(f"  observation_date formats:            {dict(detect_date_formats(df['observation_date']))}")
    print(f"  expected city-days (92 x 3):         {expected_days}")
    print(f"  distinct valid city-days observed:   {len(observed)}")
    print(f"  missing city-days vs expected:       {missing_city_days}")
    if temps.notna().any():
        print(f"  t_mean_c min / max:                  {temps.min():.1f} / {temps.max():.1f}")
    print("  PII columns: none expected in FMI feed")

    return {
        "rows": len(df),
        "columns": len(df.columns),
        "full_dupes": full_dupes,
        "null_temp_pct": null_pct(df["t_mean_c"]),
        "null_date_pct": null_pct(df["observation_date"]),
        "null_city_pct": null_pct(df["city"]),
        "inconsistent_cities": inconsistent_cities,
        "missing_city_days": missing_city_days,
        "expected_days": expected_days,
        "observed_days": len(observed),
        "date_formats": dict(detect_date_formats(df["observation_date"])),
        "temp_min": None if temps.dropna().empty else float(temps.min()),
        "temp_max": None if temps.dropna().empty else float(temps.max()),
    }


def main() -> None:
    files = {
        "energy": RAW_DIR / "energy_iot_logs.json",
        "invoices": RAW_DIR / "erp_utility_invoices.csv",
        "waste": RAW_DIR / "waste_and_tenants_manual.csv",
        "weather": RAW_DIR / "fmi_weather_daily.csv",
    }
    missing = [str(path) for path in files.values() if not path.exists()]
    if missing:
        raise SystemExit("Missing raw files:\n  " + "\n  ".join(missing))

    print("NordicGreen Hub — As-Is data profiling")
    print(f"Raw directory: {RAW_DIR}")

    energy = profile_energy(files["energy"])
    invoices = profile_invoices(files["invoices"])
    waste = profile_waste(files["waste"])
    weather = profile_weather(files["weather"])

    print_header("CROSS-SOURCE FINDINGS")
    print("Shared business key across sources: NONE")
    print("  IoT uses building_id (HEL-001 ...) with occasional blanks")
    print("  ERP uses legal_entity_id only; building_id is empty on invoice rows")
    print("  Waste/tenant file uses free-text building_name, no building_id")
    print("  FMI uses city name, with spelling variants")
    print(f"PII present in waste_and_tenants_manual.csv: {bool(waste['pii_columns'])}")
    print(f"Invoice rows without building_id: {invoices['blank_building']} / {invoices['rows']}")
    print("Profiling complete.")

    summary = {
        "energy": energy,
        "invoices": invoices,
        "waste": {k: v for k, v in waste.items() if k != "inconsistent_names"}
        | {"inconsistent_name_count": len(waste["inconsistent_names"])},
        "weather": weather,
    }
    print_header("MACHINE-READABLE SUMMARY")
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
