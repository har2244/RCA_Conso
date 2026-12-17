"""Tests for formatted consolidated workbook generation."""

from datetime import date, datetime
from io import BytesIO

import pandas as pd
from openpyxl import load_workbook
import pytest

from config.column_schema import MANDATORY_COLUMNS
from rca_consolidator.export.excel_writer import write_rca_workbook
from rca_consolidator.reporting.coverage_summary import (
    CircleCoverageRow,
    CoverageSummaryResult,
    DateCoverageRow,
)


def _dataframe() -> pd.DataFrame:
    rows = []
    for row_index in range(3):
        row = {
            column: f"{column}-{row_index}"
            for column in MANDATORY_COLUMNS
        }
        row.update(
            {
                "Date": f"2025-11-0{row_index + 1}",
                "Project": "LWE",
                "Site ID": f"00012{row_index}",
                "Outage Min.": (
                    "2.5" if row_index == 1 else row_index + 1.5
                ),
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
            }
        )
        rows.append(row)
    return pd.DataFrame(rows, columns=MANDATORY_COLUMNS)


def test_export_styles_all_records_without_changing_dataframe_values() -> None:
    dataframe = _dataframe()
    original = dataframe.copy(deep=True)

    content = write_rca_workbook(dataframe)
    workbook = load_workbook(BytesIO(content))
    worksheet = workbook["RCA_Data"]

    assert tuple(cell.value for cell in worksheet[1]) == MANDATORY_COLUMNS
    assert worksheet.max_row == 4
    assert worksheet.freeze_panes == "A2"
    assert worksheet.tables["RCADataTable"].ref == "A1:L4"
    table = worksheet.tables["RCADataTable"]
    assert table.autoFilter is not None
    assert table.autoFilter.ref == "A1:L4"
    assert table.tableStyleInfo.name == "TableStyleMedium2"
    assert not table.tableStyleInfo.showRowStripes

    header = worksheet["A1"]
    assert header.fill.fgColor.rgb.endswith("4472C4")
    assert header.font.name == "Calibri"
    assert header.font.sz == 8
    assert header.font.bold
    assert header.font.color.rgb.endswith("FFFFFF")
    assert header.alignment.horizontal == "center"
    assert header.alignment.wrap_text
    assert header.alignment.vertical == "center"
    assert worksheet["H1"].alignment.wrap_text
    assert worksheet.row_dimensions[1].height == 26

    assert worksheet["A2"].number_format == "dd-mmm-yyyy"
    assert worksheet["A2"].value == datetime(2025, 11, 1)
    assert worksheet["A2"].alignment.horizontal == "center"
    assert worksheet["D2"].value == "000120"
    assert worksheet["D2"].data_type == "s"
    assert worksheet["D2"].number_format == "@"
    assert worksheet["D2"].alignment.horizontal == "center"
    assert worksheet["I2"].value == 1.5
    assert isinstance(worksheet["I2"].value, (int, float))
    assert worksheet["I2"].number_format == "0.##"
    assert worksheet["I2"].alignment.horizontal == "center"
    assert worksheet["I3"].value == 2.5
    assert isinstance(worksheet["I3"].value, (int, float))
    assert worksheet["L2"].alignment.horizontal == "left"

    for row_index in range(2, worksheet.max_row + 1):
        assert worksheet.cell(row=row_index, column=1).fill.fgColor.rgb.endswith(
            "FFFFFF"
        )
        assert worksheet.row_dimensions[row_index].height == 17
    for row_index in range(1, worksheet.max_row + 1):
        for column_index in range(1, len(MANDATORY_COLUMNS) + 1):
            cell = worksheet.cell(row=row_index, column=column_index)
            for side in (
                cell.border.left,
                cell.border.right,
                cell.border.top,
                cell.border.bottom,
            ):
                assert side.style == "thin"
                assert side.color.rgb.endswith("D9D9D9")
            assert cell.alignment.vertical == "center"
            if row_index == 1:
                assert cell.fill.fgColor.rgb.endswith("4472C4")
                assert cell.font.name == "Calibri"
                assert cell.font.sz == 8
                assert cell.font.bold
                assert cell.font.color.rgb.endswith("FFFFFF")
                assert cell.alignment.horizontal == "center"
                assert cell.alignment.wrap_text
            else:
                assert cell.fill.fgColor.rgb.endswith("FFFFFF")
                assert cell.font.name == "Calibri"
                assert cell.font.sz == 8
                assert cell.font.color.rgb.endswith("000000")
                if column_index != len(MANDATORY_COLUMNS):
                    assert cell.alignment.horizontal == "center"

    pd.testing.assert_frame_equal(dataframe, original)
    assert dataframe["Site ID"].tolist() == ["000120", "000121", "000122"]


def test_empty_export_retains_headers_and_table() -> None:
    dataframe = pd.DataFrame(columns=MANDATORY_COLUMNS)

    content = write_rca_workbook(dataframe)
    worksheet = load_workbook(BytesIO(content))["RCA_Data"]

    assert worksheet.max_row == 1
    assert tuple(cell.value for cell in worksheet[1]) == MANDATORY_COLUMNS
    assert worksheet.tables["RCADataTable"].ref == "A1:L1"
    assert worksheet.freeze_panes == "A2"


def test_export_rejects_noncanonical_column_order() -> None:
    dataframe = _dataframe().loc[:, list(reversed(MANDATORY_COLUMNS))]

    with pytest.raises(ValueError, match="schema order"):
        write_rca_workbook(dataframe)


def test_export_includes_coverage_summary_sheet_when_provided() -> None:
    dataframe = _dataframe()
    summary = CoverageSummaryResult(
        start_date=date(2025, 11, 1),
        end_date=date(2025, 11, 2),
        total_days=2,
        complete_days=1,
        partial_days=1,
        completely_missing_days=0,
        completely_missing_dates=(),
        date_rows=(
            DateCoverageRow(date(2025, 11, 1), "Complete", (), (), 2),
            DateCoverageRow(date(2025, 11, 2), "Partial", ("OD",), (), 1),
        ),
        circle_rows=(
            CircleCoverageRow("4G Satu", "OD", 12, 1, 1, (date(2025, 11, 2),)),
        ),
    )

    content = write_rca_workbook(dataframe, coverage_summary=summary)
    workbook = load_workbook(BytesIO(content))

    assert workbook.sheetnames == ["RCA_Data", "Coverage_Summary"]
    assert tuple(cell.value for cell in workbook["RCA_Data"][1]) == MANDATORY_COLUMNS
    cov_ws = workbook["Coverage_Summary"]
    assert cov_ws["A1"].value == "Date"
    assert cov_ws["A1"].fill.fgColor.rgb.endswith("4472C4")
    assert cov_ws["A2"].value == "2025-11-01"
    assert cov_ws["A5"].value == "Project"
    assert cov_ws["A5"].fill.fgColor.rgb.endswith("4472C4")
    assert cov_ws["C6"].value == 12
