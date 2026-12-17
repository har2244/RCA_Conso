"""Tests for dynamic Date & Circle coverage summary."""

from datetime import date

import pandas as pd
import pytest

from rca_consolidator.ingestion.master_reference_reader import (
    MasterReferenceBaseline,
    ProjectCircleBaseline,
)
from rca_consolidator.reporting.coverage_summary import (
    build_coverage_summary,
    get_valid_date_bounds,
)


def _sample_baseline() -> MasterReferenceBaseline:
    return MasterReferenceBaseline(
        filename="master.xlsx",
        sheet_name="Sheet1",
        om_start_column="O&M Start - Nov-26",
        total_rows=10,
        total_active_sites=25,
        active_pairs=(
            ProjectCircleBaseline("4G Satu", "MP", 10, 10, frozenset({"S1"})),
            ProjectCircleBaseline("4G Satu", "OD", 5, 5, frozenset({"S2"})),
            ProjectCircleBaseline("LWE", "MP", 6, 6, frozenset({"S3"})),
            ProjectCircleBaseline("LWE", "OD", 4, 4, frozenset({"S4"})),
        ),
    )


def test_overlapping_circles_evaluated_separately_across_date_range() -> None:
    baseline = _sample_baseline()
    df = pd.DataFrame(
        [
            # Day 1: Complete (all 4 pairs present)
            {"Date": "2026-11-01", "Project": "4G Satu", "Circle": "MP"},
            {"Date": "2026-11-01", "Project": "4G Satu", "Circle": "OD"},
            {"Date": "2026-11-01", "Project": "LWE", "Circle": "MP"},
            {"Date": "2026-11-01", "Project": "LWE", "Circle": "OD"},
            # Day 2: Completely missing (no rows)
            # Day 3: Partial (4G Satu MP present, LWE MP missing; LWE OD present, 4G Satu OD missing)
            {"Date": "2026-11-03", "Project": "4G Satu", "Circle": "MP"},
            {"Date": "2026-11-03", "Project": "LWE", "Circle": "OD"},
        ]
    )

    bounds = get_valid_date_bounds(df)
    assert bounds == (date(2026, 11, 1), date(2026, 11, 3))

    summary = build_coverage_summary(
        df,
        baseline,
        date(2026, 11, 1),
        date(2026, 11, 3),
    )
    assert summary.total_days == 3
    assert summary.complete_days == 1
    assert summary.partial_days == 1
    assert summary.completely_missing_days == 1
    assert summary.completely_missing_dates == (date(2026, 11, 2),)

    day1, day2, day3 = summary.date_rows
    assert day1.status == "Complete"
    assert day1.missing_4g_satu_circles == ()
    assert day1.missing_lwe_circles == ()
    assert day1.submitted_records == 4

    assert day2.status == "Completely Missing"
    assert day2.missing_4g_satu_circles == ("MP", "OD")
    assert day2.missing_lwe_circles == ("MP", "OD")
    assert day2.submitted_records == 0

    assert day3.status == "Partial"
    assert day3.missing_4g_satu_circles == ("OD",)
    assert day3.missing_lwe_circles == ("MP",)
    assert day3.submitted_records == 2

    by_pair = {(r.project, r.circle): r for r in summary.circle_rows}
    assert by_pair[("4G Satu", "MP")].om_start_yes_sites == 10
    assert by_pair[("4G Satu", "MP")].present_days == 2
    assert by_pair[("4G Satu", "MP")].missing_dates == (date(2026, 11, 2),)
    assert by_pair[("LWE", "MP")].om_start_yes_sites == 6
    assert by_pair[("LWE", "MP")].missing_dates == (
        date(2026, 11, 2),
        date(2026, 11, 3),
    )


def test_rejects_inverted_date_range() -> None:
    baseline = _sample_baseline()
    df = pd.DataFrame([{"Date": "2026-11-01", "Project": "LWE", "Circle": "MP"}])
    with pytest.raises(ValueError, match="Start date"):
        build_coverage_summary(
            df,
            baseline,
            date(2026, 11, 5),
            date(2026, 11, 1),
        )


def test_normalizes_project_variants_and_full_circle_names_to_match_baseline() -> None:
    from io import BytesIO
    from datetime import datetime
    from rca_consolidator.ingestion.master_reference_reader import read_master_reference

    master_buf = BytesIO()
    pd.DataFrame(
        [
            {"Project": "4G Satu.", "Circle": "MP", "btsIpId": "S1", "O&M Start - Nov-26": "Yes"},
            {"Project": "4G Satu.", "Circle": "OD", "btsIpId": "S2", "O&M Start - Nov-26": "Yes"},
            {"Project": "4G Satu.", "Circle": "RJ", "btsIpId": "S3", "O&M Start - Nov-26": "Yes"},
            {"Project": "LWE", "Circle": "OD", "btsIpId": "S4", "O&M Start - Nov-26": "Yes"},
            {"Project": "LWE", "Circle": "CG", "btsIpId": "S5", "O&M Start - Nov-26": "Yes"},
        ]
    ).to_excel(master_buf, sheet_name="Sheet1", index=False)
    baseline = read_master_reference(BytesIO(master_buf.getvalue()), filename="4G_LWE_Data_project.xlsx")

    rca_df = pd.DataFrame(
        [
            {"Date": datetime(2026, 11, 16, 0, 0), "Project": "4G Saturation", "Circle": "Madhya Pradesh"},
            {"Date": "2026-11-16T00:00:00", "Project": "4g-satu.", "Circle": "OR-4G"},
            {"Date": "2026-11-16", "Project": "4G Satu", "Circle": " rajasthan "},
            {"Date": pd.Timestamp("2026-11-16"), "Project": "lwe", "Circle": "orissa_LWE"},
            {"Date": "2026-11-16", "Project": "LWE", "Circle": "Chhatisgarh"},
        ]
    )

    summary = build_coverage_summary(
        rca_df,
        baseline,
        date(2026, 11, 16),
        date(2026, 11, 16),
    )
    assert summary.complete_days == 1
    assert summary.partial_days == 0
    assert summary.completely_missing_days == 0
    day = summary.date_rows[0]
    assert day.status == "Complete"
    assert day.missing_4g_satu_circles == ()
    assert day.missing_lwe_circles == ()
    assert all(row.present_days == 1 and row.missing_days == 0 for row in summary.circle_rows)
