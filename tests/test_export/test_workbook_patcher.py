"""Tests for in-memory patching of uploaded RCA workbooks."""

from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from rca_consolidator.export.workbook_patcher import patch_uploaded_workbook_bytes


def _sample_workbook_bytes(*, header_row: int = 2) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "RCA_Data"
    if header_row > 1:
        ws.append(["Monthly Summary Banner"])
    ws.append(
        [
            "Date",
            "Project",
            "Circle",
            "Site ID",
            "Site Name",
            "OA",
            "BA",
            "O&M Start (Yes/No)",
            "Outage Min.",
            "Final Bucket",
            "Bucket - 2",
            "RCA",
        ]
    )
    ws.append(
        [
            "2026-12-01",
            "LWE",
            "OD",
            "S1",
            "Site 1",
            "OA1",
            "BA1",
            "No",
            15,
            "Unknown",
            "Wrong Sub",
            "orig-rca-1",
        ]
    )
    ws.append(
        [
            "2026-12-02",
            "4G Satu",
            "MP",
            "S2",
            "Site 2",
            "OA2",
            "BA2",
            "Yes",
            20,
            "TCS",
            "Fluctuation",
            "orig-rca-2",
        ]
    )
    # Apply custom style and add a second worksheet to verify preservation
    ws.cell(row=header_row + 1, column=10).font = Font(name="Arial", bold=True)
    ws.cell(row=header_row + 1, column=10).fill = PatternFill("solid", fgColor="FFFF00")

    extra = wb.create_sheet("Summary")
    extra["A1"] = "Keep Me"
    extra["B1"] = "=1+1"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_patch_uploaded_workbook_updates_only_target_cells_and_preserves_rest() -> None:
    raw = _sample_workbook_bytes(header_row=2)
    patched = patch_uploaded_workbook_bytes(
        raw,
        header_row=2,
        bucket_overrides={
            ("dec.xlsx", 3): {
                "Final Bucket": "BSNL Media",
                "Bucket - 2": "BSNL Link",
                "RCA": "fixed-rca-1",
            }
        },
        om_start_overrides={("dec.xlsx", 3): "Yes"},
        filename="dec.xlsx",
    )

    wb = load_workbook(BytesIO(patched))
    assert wb.sheetnames == ["RCA_Data", "Summary"]
    assert wb["Summary"]["A1"].value == "Keep Me"
    assert wb["Summary"]["B1"].value == "=1+1"

    ws = wb["RCA_Data"]
    # Row 3 (2026-12-01) was patched at exact Excel row 3
    assert ws.cell(row=3, column=8).value == "Yes"
    assert ws.cell(row=3, column=10).value == "BSNL Media"
    assert ws.cell(row=3, column=11).value == "BSNL Link"
    assert ws.cell(row=3, column=12).value == "fixed-rca-1"
    # Existing cell formatting preserved
    assert ws.cell(row=3, column=10).font.name == "Arial"
    assert ws.cell(row=3, column=10).fill.fgColor.rgb.endswith("FFFF00")

    # Row 4 (2026-12-02) untouched
    assert ws.cell(row=4, column=1).value == "2026-12-02"
    assert ws.cell(row=4, column=10).value == "TCS"
    assert ws.cell(row=4, column=12).value == "orig-rca-2"
