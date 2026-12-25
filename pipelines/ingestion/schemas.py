"""Official NHTSA ODI flat-file schema contracts and lightweight PII redaction.

Column definitions match the official data dictionaries archived in `docs/nhtsa_schemas/`:
- CMPL.txt (Last updated: April 30, 2026 -> 51 columns, added STATE_OF_INCIDENT & VEHICLE_OPERATOR)
- RCL.txt  (Last updated: May 2025 -> 29 columns, added DO_NOT_DRIVE & PARK_OUTSIDE)
- INV.txt  (Last updated: September 5, 2023 -> 11 columns)
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CMPL_COLUMNS: tuple[str, ...] = (
    "CMPLID",
    "ODINO",
    "MFR_NAME",
    "MAKETXT",
    "MODELTXT",
    "YEARTXT",
    "CRASH",
    "FAILDATE",
    "FIRE",
    "INJURED",
    "DEATHS",
    "COMPDESC",
    "CITY",
    "STATE",
    "VIN",
    "DATEA",
    "LDATE",
    "MILES",
    "OCCURENCES",
    "CDESCR",
    "CMPL_TYPE",
    "POLICE_RPT_YN",
    "PURCH_DT",
    "ORIG_OWNER_YN",
    "ANTI_BRAKES_YN",
    "CRUISE_CONT_YN",
    "NUM_CYLS",
    "DRIVE_TRAIN",
    "FUEL_SYS",
    "FUEL_TYPE",
    "TRANS_TYPE",
    "VEH_SPEED",
    "DOT",
    "TIRE_SIZE",
    "LOC_OF_TIRE",
    "TIRE_FAIL_TYPE",
    "ORIG_EQUIP_YN",
    "MANUF_DT",
    "SEAT_TYPE",
    "RESTRAINT_TYPE",
    "DEALER_NAME",
    "DEALER_TEL",
    "DEALER_CITY",
    "DEALER_STATE",
    "DEALER_ZIP",
    "PROD_TYPE",
    "REPAIRED_YN",
    "MEDICAL_ATTN",
    "VEHICLES_TOWED_YN",
    "STATE_OF_INCIDENT",
    "VEHICLE_OPERATOR",
)

RCL_COLUMNS: tuple[str, ...] = (
    "RECORD_ID",
    "CAMPNO",
    "MAKETXT",
    "MODELTXT",
    "YEARTXT",
    "MFGCAMPNO",
    "COMPNAME",
    "MFGNAME",
    "BGMAN",
    "ENDMAN",
    "RCLTYPECD",
    "POTAFF",
    "ODATE",
    "INFLUENCED_BY",
    "MFGTXT",
    "RCDATE",
    "DATEA",
    "RPNO",
    "FMVSS",
    "DESC_DEFECT",
    "CONEQUENCE_DEFECT",  # Official NHTSA field spelling in RCL.txt
    "CORRECTIVE_ACTION",
    "NOTES",
    "RCL_CMPT_ID",
    "MFR_COMP_NAME",
    "MFR_COMP_DESC",
    "MFR_COMP_PTNO",
    "DO_NOT_DRIVE",
    "PARK_OUTSIDE",
)

INV_COLUMNS: tuple[str, ...] = (
    "NHTSA_ACTION_NUMBER",
    "MAKE",
    "MODEL",
    "YEAR",
    "COMPNAME",
    "MFR_NAME",
    "ODATE",
    "CDATE",
    "CAMPNO",
    "SUBJECT",
    "SUMMARY",
)

# Columns containing direct personal / contact identifiers that must be stripped before AI indexing
PII_COLUMNS_TO_DROP: frozenset[str] = frozenset({"VEHICLE_OPERATOR", "DEALER_TEL"})


@dataclass(frozen=True)
class NhtsaAsset:
    """Metadata for a downloadable official NHTSA flat file."""

    key: str
    url: str
    filename: str
    dataset_type: str  # "cmpl" | "rcl" | "inv"


NHTSA_ASSETS: dict[str, NhtsaAsset] = {
    "cmpl_2025_2026": NhtsaAsset(
        key="cmpl_2025_2026",
        url="https://static.nhtsa.gov/odi/ffdd/cmpl/COMPLAINTS_RECEIVED_2025-2026.zip",
        filename="COMPLAINTS_RECEIVED_2025-2026.zip",
        dataset_type="cmpl",
    ),
    "cmpl_2020_2024": NhtsaAsset(
        key="cmpl_2020_2024",
        url="https://static.nhtsa.gov/odi/ffdd/cmpl/COMPLAINTS_RECEIVED_2020-2024.zip",
        filename="COMPLAINTS_RECEIVED_2020-2024.zip",
        dataset_type="cmpl",
    ),
    "cmpl_full": NhtsaAsset(
        key="cmpl_full",
        url="https://static.nhtsa.gov/odi/ffdd/cmpl/FLAT_CMPL.zip",
        filename="FLAT_CMPL.zip",
        dataset_type="cmpl",
    ),
    "rcl_post_2010": NhtsaAsset(
        key="rcl_post_2010",
        url="https://static.nhtsa.gov/odi/ffdd/rcl/FLAT_RCL_POST_2010.zip",
        filename="FLAT_RCL_POST_2010.zip",
        dataset_type="rcl",
    ),
    "inv_all": NhtsaAsset(
        key="inv_all",
        url="https://static.nhtsa.gov/odi/ffdd/inv/FLAT_INV.zip",
        filename="FLAT_INV.zip",
        dataset_type="inv",
    ),
}

SCOPE_ASSETS: dict[str, tuple[str, ...]] = {
    # Fast local smoke-test & Phase 0 profiling (~48MB complaints + recalls + investigations)
    "quick": ("cmpl_2025_2026", "rcl_post_2010", "inv_all"),
    # Full 45-day MVP scope (2020-2026 complaints + post-2010 recalls + all investigations)
    "mvp": ("cmpl_2020_2024", "cmpl_2025_2026", "rcl_post_2010", "inv_all"),
    # Complete historical archive since 1995 (2.2M+ complaints)
    "full": ("cmpl_full", "rcl_post_2010", "inv_all"),
}


def get_expected_columns(dataset_type: str) -> tuple[str, ...]:
    """Return the official column tuple for a NHTSA dataset type."""
    mapping = {
        "cmpl": CMPL_COLUMNS,
        "rcl": RCL_COLUMNS,
        "inv": INV_COLUMNS,
    }
    if dataset_type not in mapping:
        raise ValueError(f"Unsupported dataset_type={dataset_type!r}; expected {list(mapping)}")
    return mapping[dataset_type]


# Deterministic regex patterns for narrative PII redaction (Phase 0 preview -> Phase 2 production)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\d)")
# Standard 17-character VIN (excludes I, O, Q)
_VIN_RE = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b")


def redact_narrative_pii(text: str | None) -> tuple[str, dict[str, int]]:
    """Redact emails, US phone numbers, and 17-char VINs from free-text narratives.

    Returns the redacted string and a per-category replacement count dictionary.
    """
    if not text:
        return "", {"email": 0, "phone": 0, "vin": 0}

    counts: dict[str, int] = {}
    cleaned, counts["email"] = _EMAIL_RE.subn("[REDACTED_EMAIL]", text)
    cleaned, counts["phone"] = _PHONE_RE.subn("[REDACTED_PHONE]", cleaned)
    cleaned, counts["vin"] = _VIN_RE.subn("[REDACTED_VIN]", cleaned)
    return cleaned, counts
