"""Apply the RCA master-workbook presentation to an Excel worksheet."""

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.filters import AutoFilter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from config.column_schema import MANDATORY_COLUMNS


HEADER_BLUE = "4472C4"
LIGHT_GRAY = "D9D9D9"
WHITE = "FFFFFF"
BLACK = "000000"
TABLE_NAME = "RCADataTable"

_COLUMN_WIDTHS = {
    "Date": 14,
    "Project": 14,
    "Circle": 14,
    "Site ID": 14,
    "Site Name": 26,
    "OA": 10,
    "BA": 10,
    "O&M Start (Yes/No)": 19,
    "Outage Min.": 14,
    "Final Bucket": 22,
    "Bucket - 2": 24,
    "RCA": 80,
}


def format_rca_worksheet(worksheet: Worksheet) -> None:
    """Style RCA rows and add a filterable Excel Table without row banding."""
    headers = tuple(
        worksheet.cell(row=1, column=column_index).value
        for column_index in range(1, len(MANDATORY_COLUMNS) + 1)
    )
    if worksheet.max_column != len(MANDATORY_COLUMNS) or headers != MANDATORY_COLUMNS:
        raise ValueError(
            "RCA worksheet must contain the 12 mandatory columns in schema order."
        )

    thin_gray = Side(style="thin", color=LIGHT_GRAY)
    cell_border = Border(
        left=thin_gray,
        right=thin_gray,
        top=thin_gray,
        bottom=thin_gray,
    )
    header_fill = PatternFill(fill_type="solid", fgColor=HEADER_BLUE)
    white_fill = PatternFill(fill_type="solid", fgColor=WHITE)

    worksheet.freeze_panes = "A2"
    worksheet.row_dimensions[1].height = 26
    worksheet.sheet_view.showGridLines = False

    for column_index, column_name in enumerate(MANDATORY_COLUMNS, start=1):
        worksheet.column_dimensions[
            worksheet.cell(row=1, column=column_index).column_letter
        ].width = _COLUMN_WIDTHS[column_name]
        header_cell = worksheet.cell(row=1, column=column_index)
        header_cell.fill = header_fill
        header_cell.font = Font(name="Calibri", size=8, bold=True, color=WHITE)
        header_cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )
        header_cell.border = cell_border

    for row_index in range(2, worksheet.max_row + 1):
        worksheet.row_dimensions[row_index].height = 17
        for column_index, column_name in enumerate(MANDATORY_COLUMNS, start=1):
            cell = worksheet.cell(row=row_index, column=column_index)
            cell.fill = white_fill
            cell.border = cell_border
            cell.font = Font(name="Calibri", size=8, color=BLACK)
            cell.alignment = Alignment(
                horizontal=(
                    "left" if column_name == "RCA" else "center"
                ),
                vertical="center",
                wrap_text=False,
            )
            if column_name == "Date":
                cell.number_format = "dd-mmm-yyyy"
            elif column_name == "Site ID":
                cell.number_format = "@"
            elif column_name == "Outage Min.":
                cell.number_format = "0.##"

    table_reference = f"A1:L{max(worksheet.max_row, 1)}"
    table = Table(displayName=TABLE_NAME, ref=table_reference)
    table.autoFilter = AutoFilter(ref=table_reference)
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=False,
        showColumnStripes=False,
    )
    worksheet.add_table(table)


def format_coverage_summary_worksheet(
    worksheet: Worksheet,
    header_rows: tuple[int, ...],
) -> None:
    """Style Coverage_Summary tables with royal-blue headers and auto-fit widths."""
    thin_gray = Side(style="thin", color=LIGHT_GRAY)
    cell_border = Border(
        left=thin_gray,
        right=thin_gray,
        top=thin_gray,
        bottom=thin_gray,
    )
    header_fill = PatternFill(fill_type="solid", fgColor=HEADER_BLUE)
    white_fill = PatternFill(fill_type="solid", fgColor=WHITE)
    header_row_set = set(header_rows)

    worksheet.sheet_view.showGridLines = False

    for row_index in range(1, worksheet.max_row + 1):
        is_header = row_index in header_row_set
        has_values = any(
            worksheet.cell(row=row_index, column=col).value not in (None, "")
            for col in range(1, worksheet.max_column + 1)
        )
        if not has_values:
            continue
        worksheet.row_dimensions[row_index].height = 24 if is_header else 17
        for col_index in range(1, worksheet.max_column + 1):
            cell = worksheet.cell(row=row_index, column=col_index)
            if not is_header and cell.value in (None, "") and col_index > 1:
                # Only style populated table cells on data rows
                continue
            cell.border = cell_border
            if is_header:
                if cell.value in (None, ""):
                    cell.border = Border()
                    continue
                cell.fill = header_fill
                cell.font = Font(name="Calibri", size=8, bold=True, color=WHITE)
                cell.alignment = Alignment(
                    horizontal="center",
                    vertical="center",
                    wrap_text=True,
                )
            else:
                cell.fill = white_fill
                cell.font = Font(name="Calibri", size=8, color=BLACK)
                cell.alignment = Alignment(
                    horizontal="left" if col_index >= 3 else "center",
                    vertical="center",
                    wrap_text=False,
                )

    for col_index in range(1, worksheet.max_column + 1):
        max_len = 0
        col_letter = worksheet.cell(row=1, column=col_index).column_letter
        for row_index in range(1, worksheet.max_row + 1):
            val = worksheet.cell(row=row_index, column=col_index).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        worksheet.column_dimensions[col_letter].width = max(min(max_len + 4, 60), 12)