"""Tests for Master-Sheet O&M Start (Yes/No) cross-verification."""

import pandas as pd

from rca_consolidator.validation.om_start_verifier import (
    STATUS_MISMATCH_MASTER_NO,
    STATUS_MISMATCH_MASTER_YES,
    STATUS_NOT_IN_MASTER,
    apply_om_start_overrides,
    verify_om_start_against_master,
)


def test_verify_om_start_classifies_matches_mismatches_and_missing_sites() -> None:
    master_map = {
        "s1": "Yes",
        "s2": "Yes",
        "s3": "No",
        "s4": "No",
    }
    rca_df = pd.DataFrame(
        [
            {"Date": "2026-11-01", "Site ID": " S1 ", "Site Name": "A", "Circle": "OD", "O&M Start (Yes/No)": "yes"},
            {"Date": "2026-11-01", "Site ID": "s2", "Site Name": "B", "Circle": "OD", "O&M Start (Yes/No)": "No"},
            {"Date": "2026-11-01", "Site ID": "S3", "Site Name": "C", "Circle": "OD", "O&M Start (Yes/No)": "Yes"},
            {"Date": "2026-11-01", "Site ID": "S4", "Site Name": "D", "Circle": "OD", "O&M Start (Yes/No)": "no"},
            {"Date": "2026-11-01", "Site ID": "UNKNOWN", "Site Name": "E", "Circle": "OD", "O&M Start (Yes/No)": "Yes"},
        ]
    )

    result = verify_om_start_against_master(
        rca_df,
        master_map,
        source_filename="rca.xlsx",
        header_row=2,
    )

    assert result.total_rows == 5
    assert result.matched_yes == 1
    assert result.matched_no == 1
    assert result.mismatch_master_yes == 1
    assert result.mismatch_master_no == 1
    assert result.not_in_master == 1
    assert len(result.findings) == 3

    statuses = {f.excel_row_number: f.verification_status for f in result.findings}
    assert statuses == {
        4: STATUS_MISMATCH_MASTER_YES,
        5: STATUS_MISMATCH_MASTER_NO,
        7: STATUS_NOT_IN_MASTER,
    }


def test_apply_om_start_overrides_updates_copy_and_clears_mismatches() -> None:
    master_map = {"s2": "Yes", "s3": "No"}
    original = pd.DataFrame(
        [
            {"Date": "2026-11-01", "Site ID": "S2", "Site Name": "B", "Circle": "OD", "O&M Start (Yes/No)": "No"},
            {"Date": "2026-11-01", "Site ID": "S3", "Site Name": "C", "Circle": "OD", "O&M Start (Yes/No)": "Yes"},
        ]
    )
    updated = apply_om_start_overrides(original, {3: "Yes", 4: "No"}, header_row=2)

    assert original["O&M Start (Yes/No)"].tolist() == ["No", "Yes"]
    assert updated["O&M Start (Yes/No)"].tolist() == ["Yes", "No"]

    rechecked = verify_om_start_against_master(
        updated,
        master_map,
        source_filename="rca.xlsx",
        header_row=2,
    )
    assert rechecked.matched_yes == 1
    assert rechecked.matched_no == 1
    assert rechecked.mismatch_master_yes == 0
    assert rechecked.mismatch_master_no == 0
    assert rechecked.findings == ()
