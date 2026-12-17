"""Focused tests for conditional Above 98.5 bucket classification."""

import pandas as pd
from pathlib import Path

from config.column_schema import MANDATORY_COLUMNS
from rca_consolidator.processing.above_threshold_classifier import (
    classify_above_985_records,
)
from rca_consolidator.ingestion.excel_reader import read_rca_data
from rca_consolidator.processing.data_cleaner import clean_dataframe


def _dataframe(
    *,
    extra_columns: dict[str, object] | None = None,
    final_bucket: object = None,
    bucket_2: object = None,
    rca: object = None,
) -> pd.DataFrame:
    row = {
        column: None for column in MANDATORY_COLUMNS
    }
    row.update(
        {
            "Final Bucket": final_bucket,
            "Bucket - 2": bucket_2,
            "RCA": rca,
        }
    )
    if extra_columns:
        row.update(extra_columns)
    return pd.DataFrame([row])


def test_all_blank_classifications_are_auto_assigned() -> None:
    source = _dataframe(extra_columns={"Up Time Bucket": "Above 98.5"})
    original = source.copy(deep=True)

    result = classify_above_985_records(source)

    assert result.dataframe.loc[0, "Final Bucket"] == "BSNL Media"
    assert result.dataframe.loc[0, "Bucket - 2"] == "Fluctuation"
    assert result.dataframe.loc[0, "RCA"] == "Fluctuation"
    assert result.audit.records_containing_above_985 == 1
    assert result.audit.eligible_records == 1
    assert result.audit.successfully_classified_records == 1
    assert result.audit.not_eligible_records == 0
    pd.testing.assert_frame_equal(source, original)


def test_one_existing_classification_prevents_assignment() -> None:
    source = _dataframe(
        extra_columns={"Up Time Bucket": "Above 98.5"},
        final_bucket="TCS",
    )

    result = classify_above_985_records(source)

    assert result.dataframe.loc[0, "Final Bucket"] == "TCS"
    assert pd.isna(result.dataframe.loc[0, "Bucket - 2"])
    assert pd.isna(result.dataframe.loc[0, "RCA"])
    assert result.audit.eligible_records == 0
    assert result.audit.not_classified_populated_fields == 1
    assert result.audit.not_eligible_records == 1


def test_two_existing_classifications_prevent_assignment() -> None:
    source = _dataframe(
        extra_columns={"Up Time Bucket": "Above 98.5"},
        final_bucket="TCS",
        bucket_2="Fluctuation",
    )

    result = classify_above_985_records(source)

    assert result.dataframe.loc[0, "Final Bucket"] == "TCS"
    assert result.dataframe.loc[0, "Bucket - 2"] == "Fluctuation"
    assert pd.isna(result.dataframe.loc[0, "RCA"])
    assert result.audit.successfully_classified_records == 0


def test_all_existing_classifications_prevent_assignment() -> None:
    source = _dataframe(
        extra_columns={"Up Time Bucket": "Above 98.5"},
        final_bucket="TCS",
        bucket_2="RAC Card",
        rca="Existing RCA",
    )

    result = classify_above_985_records(source)

    assert result.dataframe.loc[0].to_dict()["Final Bucket"] == "TCS"
    assert result.dataframe.loc[0].to_dict()["Bucket - 2"] == "RAC Card"
    assert result.dataframe.loc[0].to_dict()["RCA"] == "Existing RCA"
    assert result.audit.not_eligible_records == 1


def test_numeric_98_7_is_not_a_category_match() -> None:
    source = _dataframe(extra_columns={"Up Time Bucket": 98.7})

    result = classify_above_985_records(source)

    assert result.audit.records_containing_above_985 == 0
    assert pd.isna(result.dataframe.loc[0, "Final Bucket"])


def test_whitespace_around_category_is_trimmed_for_matching() -> None:
    source = _dataframe(extra_columns={"Up Time Bucket": "  Above 98.5  "})

    result = classify_above_985_records(source)

    assert result.audit.records_containing_above_985 == 1
    assert result.audit.successfully_classified_records == 1
    assert result.dataframe.loc[0, "RCA"] == "Fluctuation"


def test_percent_suffix_matches_with_optional_suffix_and_case_insensitive() -> None:
    source = pd.DataFrame(
        [
            {**{column: None for column in MANDATORY_COLUMNS},
             "Up Time Bucket": "  ABOVE 98.5%  "},
        ]
    )

    result = classify_above_985_records(source)

    assert result.audit.records_containing_above_985 == 1
    assert result.audit.successfully_classified_records == 1
    assert result.audit.conversion_events[0].trigger_value == "  ABOVE 98.5%  "


def test_multiple_extra_columns_in_one_row_are_counted_once() -> None:
    source = _dataframe(
        extra_columns={
            "Up Time Bucket": "Above 98.5",
            "Other Extra": " Above 98.5 ",
        }
    )

    result = classify_above_985_records(source)

    assert set(result.audit.extra_columns_containing_category) == {
        "Up Time Bucket",
    }
    assert result.audit.records_containing_above_985 == 1
    assert result.audit.eligible_records == 1


def test_conversion_event_contains_before_and_after_values_and_excel_row() -> None:
    source = _dataframe(extra_columns={"Up Time Bucket": "Above 98.5"})

    result = classify_above_985_records(
        source,
        source_filename="uptime.xlsx",
        header_row=3,
    )

    assert len(result.audit.conversion_events) == 1
    event = result.audit.conversion_events[0]
    assert event.source_filename == "uptime.xlsx"
    assert event.excel_row_number == 4
    assert event.trigger_column == "Up Time Bucket"
    assert event.trigger_value == "Above 98.5"
    assert event.previous_final_bucket is None
    assert event.previous_bucket_2 is None
    assert event.previous_rca is None
    assert event.updated_final_bucket == "BSNL Media"
    assert event.updated_bucket_2 == "Fluctuation"
    assert event.updated_rca == "Fluctuation"


def test_exact_up_time_bucket_header_only_is_scanned() -> None:
    source = _dataframe(extra_columns={"Other Uptime": "Above 98.5"})

    result = classify_above_985_records(source)

    assert result.audit.records_containing_above_985 == 0
    assert result.audit.conversion_events == ()


def test_percent_suffix_is_supported() -> None:
    source = _dataframe(extra_columns={"Up Time Bucket": "Above 98.5%"})

    result = classify_above_985_records(source)

    assert result.audit.records_containing_above_985 == 1
    assert result.audit.successfully_classified_records == 1


def test_below_and_range_categories_do_not_match() -> None:
    source = pd.DataFrame(
        [
            {**{column: None for column in MANDATORY_COLUMNS},
             "Up Time Bucket": "Below 98.5%"},
            {**{column: None for column in MANDATORY_COLUMNS},
             "Up Time Bucket": "98.5-98.5%"},
        ]
    )

    result = classify_above_985_records(source)

    assert result.audit.records_containing_above_985 == 0
    assert result.audit.conversion_events == ()


def test_real_dta1_workbook_matches_supported_trigger_values() -> None:
    workbook_path = Path(__file__).resolve().parents[2] / "data" / "input" / "dta1.xlsx"
    with workbook_path.open("rb") as workbook:
        source = read_rca_data(workbook, header_row=3, filename="dta1.xlsx")

    result = classify_above_985_records(
        source,
        source_filename="dta1.xlsx",
        header_row=3,
    )

    assert "Up Time Bucket" in source.columns
    detected = source["Up Time Bucket"].map(
        lambda value: isinstance(value, str)
        and value.strip().casefold() in ("above 98.5", "above 98.5%")
    ).sum()
    assert result.audit.records_containing_above_985 == detected
    assert detected > 0
    assert result.audit.conversion_events
    assert all(
        event.trigger_value.strip().casefold() == "above 98.5%"
        for event in result.audit.conversion_events
    )


def test_classification_retains_extra_then_cleaning_produces_exact_schema() -> None:
    source = _dataframe(extra_columns={"Up Time Bucket": "Above 98.5%"})

    classified = classify_above_985_records(source).dataframe

    assert "Up Time Bucket" in classified.columns
    cleaned = clean_dataframe(classified)
    assert tuple(cleaned.columns) == MANDATORY_COLUMNS
