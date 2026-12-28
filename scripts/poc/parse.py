"""Parsing helpers for dirty source values."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d.%m.%Y",
    "%d/%m/%Y",
    "%Y%m%d",
    "%d %b %Y",
    "%d %B %Y",
)

TS_FORMATS = (
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%d.%m.%Y %H:%M:%S",
)


def is_blank(value) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    return text == "" or text.lower() in {"nan", "none", "null"}


def parse_float(value):
    if is_blank(value):
        return None
    text = str(value).strip().replace(" ", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_date(value) -> date | None:
    if is_blank(value):
        return None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def parse_month(value) -> str | None:
    if is_blank(value):
        return None
    text = str(value).strip().replace("/", "-")
    if len(text) == 7 and text[4] == "-":
        try:
            datetime.strptime(text + "-01", "%Y-%m-%d")
            return text
        except ValueError:
            return None
    parsed = parse_date(text)
    return parsed.strftime("%Y-%m") if parsed else None


def parse_hour_start(value) -> datetime | None:
    if is_blank(value):
        return None
    text = str(value).strip()
    parsed = None
    for fmt in TS_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            break
        except ValueError:
            continue
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
    helsinki = timezone(timedelta(hours=2))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=helsinki)
    parsed = parsed.astimezone(helsinki).replace(minute=0, second=0, microsecond=0)
    return parsed


def normalize_utility(value) -> str | None:
    if is_blank(value):
        return None
    text = str(value).strip().lower().replace(" ", "_")
    mapping = {
        "electricity": "electricity",
        "district_heating": "district_heating",
        "heating": "district_heating",
        "water": "water",
    }
    return mapping.get(text)


def normalize_email(value) -> str | None:
    if is_blank(value):
        return None
    text = str(value).strip().lower().replace(" at ", "@")
    if "@" not in text or "." not in text.split("@")[-1]:
        return None
    return text


def building_id_from_meter(meter_id: str | None) -> str | None:
    if is_blank(meter_id):
        return None
    parts = str(meter_id).strip().split("-")
    # MTR-HEL-001-EL
    if len(parts) >= 4 and parts[0] == "MTR":
        return f"{parts[1]}-{parts[2]}"
    return None
