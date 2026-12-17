"""Dynamic Date & Circle coverage summary against a Master Reference baseline."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pandas as pd

from rca_consolidator.ingestion.master_reference_reader import (
    MasterReferenceBaseline,
    normalize_master_circle,
    normalize_master_project,
)
from rca_consolidator.processing.data_cleaner import is_supported_iso_date


@dataclass(frozen=True)
class DateCoverageRow:
    """Coverage status and missing circles for one calendar date."""

    date: date
    status: str
    missing_4g_satu_circles: tuple[str, ...]
    missing_lwe_circles: tuple[str, ...]
    submitted_records: int


@dataclass(frozen=True)
class CircleCoverageRow:
    """Coverage summary for one active (Project, Circle) pair."""

    project: str
    circle: str
    om_start_yes_sites: int
    present_days: int
    missing_days: int
    missing_dates: tuple[date, ...]


@dataclass(frozen=True)
class CoverageSummaryResult:
    """Full date-wise and circle-wise coverage report over [start_date, end_date]."""

    start_date: date
    end_date: date
    total_days: int
    complete_days: int
    partial_days: int
    completely_missing_days: int
    completely_missing_dates: tuple[date, ...]
    date_rows: tuple[DateCoverageRow, ...]
    circle_rows: tuple[CircleCoverageRow, ...]


def _parse_calendar_date(value: object) -> date | None:
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not is_supported_iso_date(value):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return date.fromisoformat(text)
    except ValueError:
        try:
            return datetime.fromisoformat(text).date()
        except ValueError:
            return None


def get_valid_date_bounds(dataframe: pd.DataFrame) -> tuple[date, date] | None:
    """Return (min_date, max_date) across valid Date values, or None if empty."""
    if "Date" not in dataframe.columns or dataframe.empty:
        return None
    valid_dates = [
        parsed
        for value in dataframe["Date"].tolist()
        if (parsed := _parse_calendar_date(value)) is not None
    ]
    if not valid_dates:
        return None
    return min(valid_dates), max(valid_dates)


def build_coverage_summary(
    dataframe: pd.DataFrame,
    baseline: MasterReferenceBaseline,
    start_date: date,
    end_date: date,
) -> CoverageSummaryResult:
    """Evaluate daily (Project, Circle) coverage from start_date to end_date."""
    if start_date > end_date:
        raise ValueError("Start date must be on or before end date.")

    required_cols = {"Date", "Project", "Circle"}
    if not required_cols.issubset(dataframe.columns):
        missing = sorted(required_cols.difference(dataframe.columns))
        raise ValueError(
            "Coverage summary requires columns: " + ", ".join(missing) + "."
        )

    records_by_date: Counter[date] = Counter()
    pairs_by_date: dict[date, set[tuple[str, str]]] = defaultdict(set)

    for raw_date, raw_project, raw_circle in zip(
        dataframe["Date"].tolist(),
        dataframe["Project"].tolist(),
        dataframe["Circle"].tolist(),
        strict=True,
    ):
        parsed_date = _parse_calendar_date(raw_date)
        if parsed_date is None or not (start_date <= parsed_date <= end_date):
            continue
        records_by_date[parsed_date] += 1
        project = normalize_master_project(raw_project)
        circle = normalize_master_circle(raw_circle)
        if project is not None and circle is not None:
            pairs_by_date[parsed_date].add((project, circle))

    active_4g = sorted(baseline.active_4g_circles.keys())
    active_lwe = sorted(baseline.active_lwe_circles.keys())

    date_rows: list[DateCoverageRow] = []
    completely_missing_dates: list[date] = []
    complete_days = 0
    partial_days = 0
    completely_missing_days = 0

    missing_dates_by_pair: dict[tuple[str, str], list[date]] = {
        (pair.project, pair.circle): [] for pair in baseline.active_pairs
    }
    present_days_by_pair: dict[tuple[str, str], int] = {
        (pair.project, pair.circle): 0 for pair in baseline.active_pairs
    }

    total_days = (end_date - start_date).days + 1
    for offset in range(total_days):
        current_date = start_date + timedelta(days=offset)
        submitted_records = records_by_date[current_date]
        present_pairs = pairs_by_date.get(current_date, set())

        missing_4g = tuple(
            circle for circle in active_4g if ("4G Satu", circle) not in present_pairs
        )
        missing_lwe = tuple(
            circle for circle in active_lwe if ("LWE", circle) not in present_pairs
        )

        for pair_key in missing_dates_by_pair:
            if pair_key in present_pairs:
                present_days_by_pair[pair_key] += 1
            else:
                missing_dates_by_pair[pair_key].append(current_date)

        if submitted_records == 0:
            status = "Completely Missing"
            completely_missing_days += 1
            completely_missing_dates.append(current_date)
        elif not missing_4g and not missing_lwe:
            status = "Complete"
            complete_days += 1
        else:
            status = "Partial"
            partial_days += 1

        date_rows.append(
            DateCoverageRow(
                date=current_date,
                status=status,
                missing_4g_satu_circles=missing_4g,
                missing_lwe_circles=missing_lwe,
                submitted_records=submitted_records,
            )
        )

    circle_rows = tuple(
        CircleCoverageRow(
            project=pair.project,
            circle=pair.circle,
            om_start_yes_sites=pair.active_sites,
            present_days=present_days_by_pair[(pair.project, pair.circle)],
            missing_days=len(missing_dates_by_pair[(pair.project, pair.circle)]),
            missing_dates=tuple(missing_dates_by_pair[(pair.project, pair.circle)]),
        )
        for pair in baseline.active_pairs
    )

    return CoverageSummaryResult(
        start_date=start_date,
        end_date=end_date,
        total_days=total_days,
        complete_days=complete_days,
        partial_days=partial_days,
        completely_missing_days=completely_missing_days,
        completely_missing_dates=tuple(completely_missing_dates),
        date_rows=tuple(date_rows),
        circle_rows=circle_rows,
    )
