"""Remove exact duplicate RCA records from a combined standardized dataset."""

from dataclasses import dataclass
from typing import Iterable, Mapping

import pandas as pd

from config.column_schema import MANDATORY_COLUMNS


@dataclass(frozen=True)
class ExactDuplicateGroup:
    """Positions for one exact duplicate group in first-occurrence order."""

    group_id: str
    first_position: int
    duplicate_positions: tuple[int, ...]


@dataclass(frozen=True)
class DuplicateRemovalResult:
    """Deduplication output, review groups, and row counts."""

    deduplicated_dataframe: pd.DataFrame
    duplicates_detected: int
    duplicates_removed: int
    duplicates_kept: int
    duplicate_groups: tuple[ExactDuplicateGroup, ...]
    candidate_dataframe: pd.DataFrame


_MISSING_DUPLICATE_KEY = object()


def _validate_duplicate_columns(dataframe: pd.DataFrame) -> None:
    if tuple(dataframe.columns) != MANDATORY_COLUMNS:
        raise ValueError(
            "Duplicate detection requires exactly the mandatory columns "
            "in schema order."
        )


def _duplicate_key(values: Iterable[object]) -> tuple[object, ...]:
    key: list[object] = []
    for value in values:
        try:
            is_missing = bool(pd.isna(value))
        except (TypeError, ValueError):
            is_missing = False
        if is_missing:
            key.append(_MISSING_DUPLICATE_KEY)
            continue
        try:
            hash(value)
        except TypeError as exc:
            raise ValueError(
                "Duplicate detection requires scalar values in RCA columns."
            ) from exc
        key.append(value)
    return tuple(key)


def find_exact_duplicate_groups(
    dataframe: pd.DataFrame,
) -> tuple[ExactDuplicateGroup, ...]:
    """Group later exact matches by their first row across all 12 RCA columns."""
    _validate_duplicate_columns(dataframe)
    positions_by_key: dict[tuple[object, ...], list[int]] = {}
    for position, values in enumerate(
        dataframe.itertuples(index=False, name=None)
    ):
        key = _duplicate_key(values)
        positions_by_key.setdefault(key, []).append(position)

    duplicate_groups = (
        positions
        for positions in positions_by_key.values()
        if len(positions) > 1
    )
    return tuple(
        ExactDuplicateGroup(
            group_id=f"DUP-{group_number:03d}",
            first_position=positions[0],
            duplicate_positions=tuple(positions[1:]),
        )
        for group_number, positions in enumerate(duplicate_groups, start=1)
    )


def remove_exact_duplicates(
    dataframe: pd.DataFrame,
    duplicate_decisions: Mapping[str, str] | None = None,
) -> DuplicateRemovalResult:
    """Apply group decisions; callers without decisions continue to remove."""
    _validate_duplicate_columns(dataframe)
    groups = find_exact_duplicate_groups(dataframe)
    decisions = dict(duplicate_decisions or {})
    group_ids = {group.group_id for group in groups}
    unknown_group_ids = set(decisions).difference(group_ids)
    if unknown_group_ids:
        raise ValueError(
            "Duplicate decisions refer to unknown groups: "
            + ", ".join(sorted(unknown_group_ids))
        )
    invalid_decisions = {
        group_id: decision
        for group_id, decision in decisions.items()
        if decision not in ("remove", "keep")
    }
    if invalid_decisions:
        raise ValueError(
            "Duplicate decisions must be 'remove' or 'keep' for each group."
        )

    removed_positions: set[int] = set()
    duplicates_detected = 0
    duplicates_removed = 0
    duplicates_kept = 0
    for group in groups:
        duplicates_detected += len(group.duplicate_positions)
        if decisions.get(group.group_id, "remove") == "remove":
            removed_positions.update(group.duplicate_positions)
            duplicates_removed += len(group.duplicate_positions)
        else:
            duplicates_kept += len(group.duplicate_positions)

    retained_positions = [
        position
        for position in range(len(dataframe))
        if position not in removed_positions
    ]
    return DuplicateRemovalResult(
        deduplicated_dataframe=dataframe.iloc[retained_positions].copy(deep=True),
        duplicates_detected=duplicates_detected,
        duplicates_removed=duplicates_removed,
        duplicates_kept=duplicates_kept,
        duplicate_groups=groups,
        candidate_dataframe=dataframe.copy(deep=True),
    )