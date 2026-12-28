"""PoC paths, versions, and runtime settings."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
POC_DIR = ROOT / "data" / "poc"
DB_PATH = POC_DIR / "nordicgreen.db"

TRANSFORMATION_VERSION = "poc-silver-gold-1.0.0"
DEFAULT_PII_SALT = "poc-dev-salt-not-for-production"
PII_SALT = os.environ.get("NORDICGREEN_PII_SALT", DEFAULT_PII_SALT)

SPIKE_KWH = 500.0
HDD_BASE_C = 17.0
WEATHER_COVERAGE_MIN = 0.95
INVOICE_RECON_TOLERANCE = 0.01

SOURCE_FILES = {
    "IOT_HELEN_FORTUM": RAW_DIR / "energy_iot_logs.json",
    "ERP_FINANCE": RAW_DIR / "erp_utility_invoices.csv",
    "BUILDING_MANAGER_XLS": RAW_DIR / "waste_and_tenants_manual.csv",
    "FMI_OPEN_DATA": RAW_DIR / "fmi_weather_daily.csv",
}
