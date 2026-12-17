"""Conditional classification of rows containing Above 98.5 in extra columns."""

from dataclasses import dataclass
from typing import Hashable, Sequence

import pandas as pd

from config.column_schema import MANDATORY_COLUMNS
from rca_consolidator.processing.data_cleaner import is_blank_value


ABOVE_985_CATEGORY = "Above 98.5"
UP_TIME_BUCKET_COLUMN = "Up Time Bucket"
ASSIGNED_FINAL_BUCKET = "BSNL Media"
ASSIGNED_BUCKET_2 = "Fluctuation"
ASSIGNED_RCA = "Fluctuation"
CLASSIFICATION_COLUMNS = ("Final Bucket", "Bucket - 2", "RCA")
SUPPORTED_ABOVE_985_VALUES = frozenset(("above 98.5", "above 98.5%"))


def is_supported_above_985_value(value: object) -> bool:
    """Return whether a string is either supported Above 98.5 category."""
    return (
        isinstance(value, str)
        and value.strip().casefold() in SUPPORTED_ABOVE_985_VALUES
    )


@dataclass(frozen=True)
class AboveThresholdClassificationAudit:
    """Counts for Above 98.5 rows and the conditional classification outcome."""

    extra_columns_scanned: tuple[Hashable, ...]
    extra_columns_containing_category: tuple[Hashable, ...]
    records_containing_above_985: int
    eligible_records: int
    successfully_classified_records: int
    not_classified_populated_fields: int
    not_eligible_records: int
    conversion_events: tuple["AboveThresholdConversionEvent", ...] = ()


@dataclass(frozen=True)
class AboveThresholdConversionEvent:
    """One row that was actually modified by Above 98.5 classification."""

    source_filename: str
    excel_row_number: int
    trigger_column: Hashable
    trigger_value: object
    previous_final_bucket: object
    previous_bucket_2: object
    previous_rca: object
    updated_final_bucket: object
    updated_bucket_2: object
    updated_rca: object
    reason: str


@dataclass(frozen=True)
class AboveThresholdClassificationResult:
    """In-memory classified copy and corresponding audit counts."""

    dataframe: pd.DataFrame
    audit: AboveThresholdClassificationAudit


def classify_above_985_records(
    dataframe: pd.DataFrame,
    *,
    source_filename: str = "<uploaded file>",
    header_row: int = 1,
) -> AboveThresholdClassificationResult:
    """Classify eligible rows using only extra source columns.

    The input is never modified. A row is counted once even if the category
    appears in multiple extra columns. Numeric values are not considered matches.
    """
    if header_row < 1:
        raise ValueError("header_row must be a positive one-based row number.")
    missing_columns = tuple(
        column for column in CLASSIFICATION_COLUMNS if column not in dataframe.columns
    )
    duplicate_columns = tuple(
        column
        for column in CLASSIFICATION_COLUMNS
        if sum(header == column for header in dataframe.columns) > 1
    )
    if missing_columns or duplicate_columns:
        raise ValueError(
            "Above 98.5 classification requires Final Bucket, Bucket - 2, "
            "and RCA exactly once."
        )

    extra_columns = tuple(
        column
        for column in dataframe.columns
        if column not in MANDATORY_COLUMNS
    )
    trigger_columns = tuple(
        column
        for column in dataframe.columns
        if column == UP_TIME_BUCKET_COLUMN
    )
    containing_columns: list[Hashable] = []
    category_row_positions: set[int] = set()

    for column in trigger_columns:
        column_contains_category = False
        for row_position, value in enumerate(dataframe[column].tolist()):
            if is_supported_above_985_value(value):
                category_row_positions.add(row_position)
                column_contains_category = True
        if column_contains_category:
            containing_columns.append(column)

    classified = dataframe.copy(deep=True)
    eligible_row_positions: set[int] = set()
    conversion_events: list[AboveThresholdConversionEvent] = []

    for row_position in category_row_positions:
        if all(
            is_blank_value(classified[column].iloc[row_position])
            for column in CLASSIFICATION_COLUMNS
        ):
            eligible_row_positions.add(row_position)
            previous_values = {
                column: classified[column].iloc[row_position]
                for column in CLASSIFICATION_COLUMNS
            }
            trigger_column = UP_TIME_BUCKET_COLUMN
            trigger_value = (
                classified[trigger_column].iloc[row_position]
                if trigger_column in classified.columns
                else ABOVE_985_CATEGORY
            )
            for column, assigned_value in (
                ("Final Bucket", ASSIGNED_FINAL_BUCKET),
                ("Bucket - 2", ASSIGNED_BUCKET_2),
                ("RCA", ASSIGNED_RCA),
            ):
                classified.iat[row_position, classified.columns.get_loc(column)] = (
                    assigned_value
                )
            conversion_events.append(
                AboveThresholdConversionEvent(
                    source_filename=source_filename,
                    excel_row_number=header_row + row_position + 1,
                    trigger_column=trigger_column,
                    trigger_value=trigger_value,
                    previous_final_bucket=previous_values["Final Bucket"],
                    previous_bucket_2=previous_values["Bucket - 2"],
                    previous_rca=previous_values["RCA"],
                    updated_final_bucket=ASSIGNED_FINAL_BUCKET,
                    updated_bucket_2=ASSIGNED_BUCKET_2,
                    updated_rca=ASSIGNED_RCA,
                    reason=(
                        f"Up Time Bucket = {trigger_value} and all three "
                        "classification fields were blank."
                    ),
                )
            )

    total_records = len(category_row_positions)
    eligible_records = len(eligible_row_positions)
    not_eligible_records = total_records - eligible_records
    audit = AboveThresholdClassificationAudit(
        extra_columns_scanned=extra_columns,
        extra_columns_containing_category=tuple(containing_columns),
        records_containing_above_985=total_records,
        eligible_records=eligible_records,
        successfully_classified_records=eligible_records,
        not_classified_populated_fields=not_eligible_records,
        not_eligible_records=not_eligible_records,
        conversion_events=tuple(conversion_events),
    )
    return AboveThresholdClassificationResult(
        dataframe=classified,
        audit=audit,
    )


def aggregate_above_threshold_audits(
    audits: Sequence[AboveThresholdClassificationAudit],
) -> AboveThresholdClassificationAudit:
    """Sum per-file Above 98.5 classification counts into a batch audit."""
    extra_columns_scanned: list[Hashable] = []
    containing_columns: list[Hashable] = []
    for audit in audits:
        for column in audit.extra_columns_scanned:
            if column not in extra_columns_scanned:
                extra_columns_scanned.append(column)
        for column in audit.extra_columns_containing_category:
            if column not in containing_columns:
                containing_columns.append(column)

    return AboveThresholdClassificationAudit(
        extra_columns_scanned=tuple(extra_columns_scanned),
        extra_columns_containing_category=tuple(containing_columns),
        records_containing_above_985=sum(
            audit.records_containing_above_985 for audit in audits
        ),
        eligible_records=sum(audit.eligible_records for audit in audits),
        successfully_classified_records=sum(
            audit.successfully_classified_records for audit in audits
        ),
        not_classified_populated_fields=sum(
            audit.not_classified_populated_fields for audit in audits
        ),
        not_eligible_records=sum(
            audit.not_eligible_records for audit in audits
        ),
        conversion_events=tuple(
            event
            for audit in audits
            for event in audit.conversion_events
        ),
    )
