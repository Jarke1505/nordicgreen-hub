"""Governed reference data for the PoC: buildings, entities, aliases, factors."""

from __future__ import annotations

BUILDINGS = [
    {"building_id": "HEL-001", "building_name": "Kamppi Office Center", "canonical_city": "Helsinki", "gross_floor_area_m2": 12400.0, "heating_type": "district_heating"},
    {"building_id": "HEL-002", "building_name": "Ruoholahti Business Park", "canonical_city": "Helsinki", "gross_floor_area_m2": 18600.0, "heating_type": "district_heating"},
    {"building_id": "HEL-003", "building_name": "Pasila Tripla Annex", "canonical_city": "Helsinki", "gross_floor_area_m2": 9800.0, "heating_type": "district_heating"},
    {"building_id": "HEL-004", "building_name": "Kalasatama Hub", "canonical_city": "Helsinki", "gross_floor_area_m2": 15200.0, "heating_type": "district_heating"},
    {"building_id": "HEL-005", "building_name": "Toolo Commercial House", "canonical_city": "Helsinki", "gross_floor_area_m2": 7400.0, "heating_type": "district_heating"},
    {"building_id": "HEL-006", "building_name": "Herttoniemi Logistics", "canonical_city": "Helsinki", "gross_floor_area_m2": 22100.0, "heating_type": "district_heating"},
    {"building_id": "ESP-001", "building_name": "Keilaniemi Tower", "canonical_city": "Espoo", "gross_floor_area_m2": 16800.0, "heating_type": "district_heating"},
    {"building_id": "ESP-002", "building_name": "Otaniemi Innovation", "canonical_city": "Espoo", "gross_floor_area_m2": 11300.0, "heating_type": "district_heating"},
    {"building_id": "ESP-003", "building_name": "Leppavaara Galleria Office", "canonical_city": "Espoo", "gross_floor_area_m2": 9100.0, "heating_type": "district_heating"},
    {"building_id": "ESP-004", "building_name": "Tapiola Center Wing", "canonical_city": "Espoo", "gross_floor_area_m2": 8700.0, "heating_type": "district_heating"},
    {"building_id": "ESP-005", "building_name": "Matinkyla Business", "canonical_city": "Espoo", "gross_floor_area_m2": 10500.0, "heating_type": "district_heating"},
    {"building_id": "VAN-001", "building_name": "Aviapolis Plaza", "canonical_city": "Vantaa", "gross_floor_area_m2": 13900.0, "heating_type": "district_heating"},
    {"building_id": "VAN-002", "building_name": "Tikkurila Station Offices", "canonical_city": "Vantaa", "gross_floor_area_m2": 7600.0, "heating_type": "district_heating"},
    {"building_id": "VAN-003", "building_name": "Jumbo Retail Park Office", "canonical_city": "Vantaa", "gross_floor_area_m2": 19400.0, "heating_type": "district_heating"},
    {"building_id": "VAN-004", "building_name": "Myyrmaki Commercial", "canonical_city": "Vantaa", "gross_floor_area_m2": 8200.0, "heating_type": "district_heating"},
]

LEGAL_ENTITIES = [
    {"legal_entity_id": "LE-1001", "legal_entity_name": "NordicGreen Helsinki Oy"},
    {"legal_entity_id": "LE-1002", "legal_entity_name": "NordicGreen Espoo Oy"},
    {"legal_entity_id": "LE-1003", "legal_entity_name": "NordicGreen Vantaa Oy"},
    {"legal_entity_id": "LE-2001", "legal_entity_name": "NordicGreen Capital Holding Oy"},
]

CAPITAL_BUILDINGS = {"HEL-004", "HEL-006", "ESP-001", "VAN-001", "VAN-003"}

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

CITY_ALIASES = {
    "Helsinki": "Helsinki",
    "helsinki": "Helsinki",
    "HKI": "Helsinki",
    "Helsingfors": "Helsinki",
    "Espoo": "Espoo",
    "espoo": "Espoo",
    "ESPOO": "Espoo",
    "Espo": "Espoo",
    "Vantaa": "Vantaa",
    "vantaa": "Vantaa",
    "Vanda": "Vantaa",
}

# Location-based PoC factors, versioned for lineage. Not official Motiva publications.
EMISSION_FACTORS = [
    {"energy_type": "electricity", "geography": "FI", "scope": "SCOPE_2", "factor_kgco2e_per_kwh": 0.066, "factor_version": "EF-FI-2026"},
    {"energy_type": "district_heating", "geography": "FI", "scope": "SCOPE_2", "factor_kgco2e_per_kwh": 0.140, "factor_version": "EF-FI-2026"},
]

# Illustrative monthly HDD_ref (S17) for weather normalisation in the PoC.
HDD_REFERENCE = {
    ("Helsinki", "2026-10"): 180.0,
    ("Helsinki", "2026-11"): 360.0,
    ("Helsinki", "2026-12"): 480.0,
    ("Espoo", "2026-10"): 185.0,
    ("Espoo", "2026-11"): 365.0,
    ("Espoo", "2026-12"): 490.0,
    ("Vantaa", "2026-10"): 190.0,
    ("Vantaa", "2026-11"): 375.0,
    ("Vantaa", "2026-12"): 500.0,
}

UTILITY_TYPES = ("electricity", "district_heating", "water")
ALLOCATION_KEY_VERSION = "ALLOC-2026-Q4-v1"


def buildings_for_entity(legal_entity_id: str) -> list[dict]:
    if legal_entity_id == "LE-2001":
        return [b for b in BUILDINGS if b["building_id"] in CAPITAL_BUILDINGS]
    city = {"LE-1001": "Helsinki", "LE-1002": "Espoo", "LE-1003": "Vantaa"}[legal_entity_id]
    return [
        b
        for b in BUILDINGS
        if b["canonical_city"] == city and b["building_id"] not in CAPITAL_BUILDINGS
    ]


def approved_allocation_rows() -> list[dict]:
    rows = []
    for entity in LEGAL_ENTITIES:
        owned = buildings_for_entity(entity["legal_entity_id"])
        total_area = sum(b["gross_floor_area_m2"] for b in owned)
        for utility in UTILITY_TYPES:
            for building in owned:
                rows.append(
                    {
                        "legal_entity_id": entity["legal_entity_id"],
                        "building_id": building["building_id"],
                        "utility_type": utility,
                        "allocation_weight": building["gross_floor_area_m2"] / total_area,
                        "allocation_method": "APPROVED_WEIGHT",
                        "allocation_key_version": ALLOCATION_KEY_VERSION,
                    }
                )
    return rows


def building_name_aliases() -> dict[str, str]:
    aliases = {}
    for building in BUILDINGS:
        aliases[building["building_name"]] = building["building_id"]
        for typo in BUILDING_NAME_TYPOS.get(building["building_name"], []):
            aliases[typo] = building["building_id"]
    return aliases
