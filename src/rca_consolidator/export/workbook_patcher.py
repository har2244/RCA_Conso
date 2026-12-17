"""Patch edited cells in an uploaded RCA workbook strictly in memory."""

from io import BytesIO
from typing import Mapping

from openpyxl import load_workbook

from config.column_schema import MANDATORY_COLUMNS
from rca_consolidator.ingestion.sheet_detector import RCA_DATA_SHEET
from rca_consolidator.processing.column_mapper import _normalize_column_name


def _filter_row_overrides(
    overrides: Mapping[object, Mapping[str, object]] | None,
    filename: str | None,
) -> dict[int, dict[str, object]]:
    if not overrides:
        return {}
    clean_target = filename.strip() if isinstance(filename, str) else None
    resolved: dict[int, dict[str, object]] = {}
    for key, updates in overrides.items():
        if isinstance(key, int):
            resolved[key] = dict(updates)
        elif isinstance(key, tuple) and len(key) == 2:
            key_name, excel_row = key
            if clean_target is None or str(key_name).strip() == clean_target:
                resolved[int(excel_row)] = dict(updates)
    return resolved


def _filter_om_overrides(
    om_start_overrides: Mapping[object, str] | None,
    filename: str | None,
) -> dict[int, str]:
    if not om_start_overrides:
        return {}
    clean_target = filename.strip() if isinstance(filename, str) else None
    resolved: dict[int, str] = {}
    for key, value in om_start_overrides.items():
        if isinstance(key, int):
            resolved[key] = value
        elif isinstance(key, tuple) and len(key) == 2:
            key_name, excel_row = key
            if clean_target is None or str(key_name).strip() == clean_target:
                resolved[int(excel_row)] = value
    return resolved


def patch_uploaded_workbook_bytes(
    workbook_bytes: bytes,
    header_row: int,
    bucket_overrides: Mapping[object, Mapping[str, object]],
    om_start_overrides: Mapping[object, str] | None = None,
    *,
    filename: str | None = None,
    is_xlsm: bool = False,
) -> bytes:
    """Apply cell-level overrides to RCA_Data on an in-memory workbook copy.

    All other rows, dates, columns, worksheets, formulas, and existing cell
    styles/formatting are left completely untouched.
    """
    if header_row < 1:
        raise ValueError("header_row must be a positive one-based row number.")

    workbook = load_workbook(BytesIO(workbook_bytes), keep_vba=is_xlsm)
    if RCA_DATA_SHEET not in workbook.sheetnames:
        raise ValueError(f"Worksheet '{RCA_DATA_SHEET}' was not found.")

    worksheet = workbook[RCA_DATA_SHEET]
    if header_row > worksheet.max_row:
        raise ValueError(
            f"Header row {header_row} exceeds worksheet max row {worksheet.max_row}."
        )

    normalized_to_canonical = {
        _normalize_column_name(col): col for col in MANDATORY_COLUMNS
    }
    col_index_by_name: dict[str, int] = {}
    for cell in worksheet[header_row]:
        if cell.value is None:
            continue
        norm = _normalize_column_name(str(cell.value))
        canonical = normalized_to_canonical.get(norm)
        if canonical is not None and canonical not in col_index_by_name:
            col_index_by_name[canonical] = cell.column

    row_bucket_updates = _filter_row_overrides(bucket_overrides, filename)
    row_om_updates = _filter_om_overrides(om_start_overrides, filename)

    all_rows = sorted(set(row_bucket_updates) | set(row_om_updates))
    for excel_row in all_rows:
        if excel_row <= header_row or excel_row > worksheet.max_row:
            continue
        updates = dict(row_bucket_updates.get(excel_row, {}))
        if excel_row in row_om_updates:
            updates["O&M Start (Yes/No)"] = row_om_updates[excel_row]
        for col_name, new_value in updates.items():
            col_idx = col_index_by_name.get(col_name)
            if col_idx is not None:
                worksheet.cell(row=excel_row, column=col_idx).value = new_value

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
