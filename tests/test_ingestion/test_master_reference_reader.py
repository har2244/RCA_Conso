"""Tests for dynamic Master Site / Project Reference workbook parsing."""

from io import BytesIO

import pandas as pd
import pytest

from rca_consolidator.ingestion.master_reference_reader import (
    MasterReferenceError,
    read_master_reference,
)


def _master_bytes(
    rows: list[dict[str, object]],
    *,
    sheet_name: str = "Sheet1",
) -> bytes:
    buffer = BytesIO()
    df = pd.DataFrame(rows)
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=sheet_name, index=False)
    return buffer.getvalue()


def test_reads_dynamic_om_column_and_changing_counts() -> None:
    oct_bytes = _master_bytes(
        [
            {
                "Project": "4G Satu.",
                "Circle": " mp ",
                "btsIpId": "SITE-1",
                "O&M Start - Oct-26": "Yes",
            },
            {
                "Project": "4G Saturation",
                "Circle": "mp",
                "btsIpId": "SITE-2",
                "O&M Start - Oct-26": "No",
            },
            {
                "Project": "lwe",
                "Circle": "od",
                "btsIpId": "SITE-3",
                "O&M Start - Oct-26": " yes ",
            },
        ]
    )
    nov_bytes = _master_bytes(
        [
            {
                "Project": "4G Satu",
                "Circle": "MP",
                "Site ID": "SITE-1",
                "O&M Start - Nov-26": "Yes",
            },
            {
                "Project": "4G Satu",
                "Circle": "MP",
                "Site ID": "SITE-2",
                "O&M Start - Nov-26": "Yes",
            },
            {
                "Project": "LWE",
                "Circle": "CUSTOM_NEW",
                "Site ID": "SITE-9",
                "O&M Start - Nov-26": "Yes",
            },
        ],
        sheet_name="MasterSites",
    )

    oct_stream = BytesIO(oct_bytes)
    oct_stream.seek(5)
    oct_baseline = read_master_reference(oct_stream, filename="oct.xlsx")
    assert oct_stream.tell() == 5
    assert oct_baseline.sheet_name == "Sheet1"
    assert oct_baseline.om_start_column == "O&M Start - Oct-26"
    assert oct_baseline.active_4g_circles == {"MP": 1}
    assert oct_baseline.active_lwe_circles == {"OD": 1}
    assert oct_baseline.total_active_sites == 2

    nov_baseline = read_master_reference(BytesIO(nov_bytes), filename="nov.xlsx")
    assert nov_baseline.sheet_name == "MasterSites"
    assert nov_baseline.om_start_column == "O&M Start - Nov-26"
    assert nov_baseline.active_4g_circles == {"MP": 2}
    assert nov_baseline.active_lwe_circles == {"CUSTOM_NEW": 1}
    assert nov_baseline.total_active_sites == 3


def test_rejects_missing_required_columns() -> None:
    content = _master_bytes([{"Project": "LWE", "Circle": "OD"}])
    with pytest.raises(MasterReferenceError, match="O&M Start\\*"):
        read_master_reference(BytesIO(content), filename="bad.xlsx")


def test_rejects_zero_active_om_yes_rows() -> None:
    content = _master_bytes(
        [
            {
                "Project": "LWE",
                "Circle": "OD",
                "btsIpId": "S1",
                "O&M Start (Yes/No)": "No",
            }
        ]
    )
    with pytest.raises(MasterReferenceError, match="O&M Start = Yes"):
        read_master_reference(BytesIO(content), filename="empty_active.xlsx")
