"""Starter unit tests for NHTSA schema contracts and deterministic PII redaction."""

from pipelines.ingestion.schemas import (
    CMPL_COLUMNS,
    INV_COLUMNS,
    PII_COLUMNS_TO_DROP,
    RCL_COLUMNS,
    get_expected_columns,
    redact_narrative_pii,
)


def test_official_schema_column_counts() -> None:
    # Verified against official CMPL.txt (Apr 2026), RCL.txt (May 2025), INV.txt (Sep 2023)
    assert len(CMPL_COLUMNS) == 51
    assert len(RCL_COLUMNS) == 29
    assert len(INV_COLUMNS) == 11
    assert len(set(CMPL_COLUMNS)) == 51
    assert len(set(RCL_COLUMNS)) == 29
    assert len(set(INV_COLUMNS)) == 11


def test_schema_includes_2026_drift_and_pii_fields() -> None:
    cols = get_expected_columns("cmpl")
    assert cols[49] == "STATE_OF_INCIDENT"
    assert cols[50] == "VEHICLE_OPERATOR"
    assert "VEHICLE_OPERATOR" in PII_COLUMNS_TO_DROP


def test_redact_narrative_pii_scrubs_email_phone_and_vin() -> None:
    sample = (
        "DRIVER REPORTED FIRE ON 5YJ3E1EA7LF123456. "
        "CALL (312) 555-0199 OR EMAIL owner.test@example.com FOR PHOTOS."
    )
    cleaned, counts = redact_narrative_pii(sample)
    assert "5YJ3E1EA7LF123456" not in cleaned
    assert "555-0199" not in cleaned
    assert "owner.test@example.com" not in cleaned
    assert "[REDACTED_VIN]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert counts == {"email": 1, "phone": 1, "vin": 1}


def test_redact_narrative_pii_handles_none_and_clean_text() -> None:
    assert redact_narrative_pii(None) == ("", {"email": 0, "phone": 0, "vin": 0})
    text = "BRAKE PEDAL WENT TO FLOOR AT 35 MPH."
    cleaned, counts = redact_narrative_pii(text)
    assert cleaned == text
    assert counts == {"email": 0, "phone": 0, "vin": 0}
