"""Cross-verify uploaded RCA O&M Start (Yes/No) values against a Master Reference."""

from dataclasses import dataclass
from typing import Mapping

import pandas as pd

from rca_consolidator.processing.data_cleaner import is_blank_value


STATUS_MATCHED_YES = "Matched (O&M Start = Yes)"
STATUS_MATCHED_NO = "Matched (O&M Start = No)"
STATUS_MISMATCH_MASTER_YES = "Mismatch — Master is Yes, Uploaded is No/Blank"
STATUS_MISMATCH_MASTER_NO = "Mismatch — Master is No, Uploaded is Yes"
STATUS_NOT_IN_MASTER = "Site ID Not Found in Master Sheet"

OM_START_COLUMN = "O&M Start (Yes/No)"


@dataclass(frozen=True)
class OmStartFinding:
    """One mismatched or unmatched RCA row compared against the master sheet."""

    source_filename: str
    excel_row_number: int
    date_value: object
    site_id: object
    site_name: object
    circle: object
    uploaded_om_start: str
    master_om_start: str
    verification_status: str
    is_mismatch: bool


@dataclass(frozen=True)
class OmStartFileVerificationResult:
    """Per-file O&M Start verification counts and findings."""

    filename: str
    total_rows: int
    matched_yes: int
    matched_no: int
    mismatch_master_yes: int
    mismatch_master_no: int
    not_in_master: int
    findings: tuple[OmStartFinding, ...]


def normalize_site_id(value: object) -> str | None:
    """Normalize a Site ID for case-insensitive trimmed lookup."""
    if value is None or is_blank_value(value):
        return None
    text = str(value).strip().casefold()
    return text or None


def normalize_om_start(value: object) -> str:
    """Normalize an O&M Start value to 'Yes', 'No', '', or trimmed text."""
    if value is None or is_blank_value(value):
        return ""
    text = str(value).strip()
    lowered = text.casefold()
    if lowered == "yes":
        return "Yes"
    if lowered == "no":
        return "No"
    return text


def verify_om_start_against_master(
    dataframe: pd.DataFrame,
    site_om_status: Mapping[str, str],
    *,
    source_filename: str,
    header_row: int = 1,
) -> OmStartFileVerificationResult:
    """Compare every RCA row's Site ID and O&M Start against the master lookup."""
    if header_row < 1:
        raise ValueError("header_row must be a positive one-based row number.")

    matched_yes = 0
    matched_no = 0
    mismatch_master_yes = 0
    mismatch_master_no = 0
    not_in_master = 0
    findings: list[OmStartFinding] = []

    site_ids = (
        dataframe["Site ID"].tolist()
        if "Site ID" in dataframe.columns
        else [None] * len(dataframe)
    )
    om_values = (
        dataframe[OM_START_COLUMN].tolist()
        if OM_START_COLUMN in dataframe.columns
        else [None] * len(dataframe)
    )
    dates = (
        dataframe["Date"].tolist()
        if "Date" in dataframe.columns
        else [None] * len(dataframe)
    )
    site_names = (
        dataframe["Site Name"].tolist()
        if "Site Name" in dataframe.columns
        else [None] * len(dataframe)
    )
    circles = (
        dataframe["Circle"].tolist()
        if "Circle" in dataframe.columns
        else [None] * len(dataframe)
    )

    for row_pos, (raw_site, raw_om, raw_date, raw_name, raw_circle) in enumerate(
        zip(site_ids, om_values, dates, site_names, circles, strict=True)
    ):
        excel_row = header_row + row_pos + 1
        norm_site = normalize_site_id(raw_site)
        uploaded_om = normalize_om_start(raw_om)

        if norm_site is None or norm_site not in site_om_status:
            not_in_master += 1
            findings.append(
                OmStartFinding(
                    source_filename=source_filename,
                    excel_row_number=excel_row,
                    date_value=raw_date,
                    site_id=raw_site,
                    site_name=raw_name,
                    circle=raw_circle,
                    uploaded_om_start=uploaded_om or "—",
                    master_om_start="Not Found",
                    verification_status=STATUS_NOT_IN_MASTER,
                    is_mismatch=False,
                )
            )
            continue

        master_om = normalize_om_start(site_om_status[norm_site])
        if master_om == "Yes" and uploaded_om == "Yes":
            matched_yes += 1
        elif master_om == "Yes" and uploaded_om != "Yes":
            mismatch_master_yes += 1
            findings.append(
                OmStartFinding(
                    source_filename=source_filename,
                    excel_row_number=excel_row,
                    date_value=raw_date,
                    site_id=raw_site,
                    site_name=raw_name,
                    circle=raw_circle,
                    uploaded_om_start=uploaded_om or "—",
                    master_om_start="Yes",
                    verification_status=STATUS_MISMATCH_MASTER_YES,
                    is_mismatch=True,
                )
            )
        elif master_om == "No" and uploaded_om == "Yes":
            mismatch_master_no += 1
            findings.append(
                OmStartFinding(
                    source_filename=source_filename,
                    excel_row_number=excel_row,
                    date_value=raw_date,
                    site_id=raw_site,
                    site_name=raw_name,
                    circle=raw_circle,
                    uploaded_om_start=uploaded_om or "—",
                    master_om_start="No",
                    verification_status=STATUS_MISMATCH_MASTER_NO,
                    is_mismatch=True,
                )
            )
        else:
            matched_no += 1

    return OmStartFileVerificationResult(
        filename=source_filename,
        total_rows=len(dataframe),
        matched_yes=matched_yes,
        matched_no=matched_no,
        mismatch_master_yes=mismatch_master_yes,
        mismatch_master_no=mismatch_master_no,
        not_in_master=not_in_master,
        findings=tuple(findings),
    )


def apply_om_start_overrides(
    dataframe: pd.DataFrame,
    overrides_by_excel_row: Mapping[int, str],
    *,
    header_row: int = 1,
) -> pd.DataFrame:
    """Apply in-memory O&M Start (Yes/No) overrides keyed by Excel row."""
    if header_row < 1:
        raise ValueError("header_row must be a positive one-based row number.")
    updated = dataframe.copy(deep=True)
    updated.attrs = dataframe.attrs.copy()
    if not overrides_by_excel_row or updated.empty or OM_START_COLUMN not in updated.columns:
        return updated

    col_idx = updated.columns.get_loc(OM_START_COLUMN)
    if not isinstance(col_idx, int):
        return updated

    for excel_row_number, new_value in overrides_by_excel_row.items():
        row_pos = excel_row_number - header_row - 1
        if 0 <= row_pos < len(updated):
            updated.iat[row_pos, col_idx] = new_value
    return updated
