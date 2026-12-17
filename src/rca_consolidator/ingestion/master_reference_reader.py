"""Read and parse a dynamic Master Site / Project Reference workbook."""

from dataclasses import dataclass, field
import re
import unicodedata
from typing import BinaryIO, Mapping
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from rca_consolidator.ingestion.excel_reader import (
    EmptyWorksheetError,
    ExcelReadError,
)
from rca_consolidator.processing.data_cleaner import is_blank_value


class MasterReferenceError(ExcelReadError):
    """Raised when the master reference workbook fails schema or data checks."""


@dataclass(frozen=True)
class ProjectCircleBaseline:
    """Dynamic site counts and active IDs for one (Project, Circle) pair."""

    project: str
    circle: str
    total_sites: int
    active_sites: int
    active_site_ids: frozenset[str]


@dataclass(frozen=True)
class MasterReferenceBaseline:
    """Parsed active (Project, Circle) baseline from a master workbook."""

    filename: str
    sheet_name: str
    om_start_column: str
    total_rows: int
    total_active_sites: int
    active_pairs: tuple[ProjectCircleBaseline, ...]
    has_site_id_column: bool = False
    site_om_status: Mapping[str, str] = field(default_factory=dict)

    @property
    def active_4g_circles(self) -> dict[str, int]:
        """Return active 4G Satu circles mapped to their O&M Start = Yes counts."""
        return {
            pair.circle: pair.active_sites
            for pair in self.active_pairs
            if pair.project == "4G Satu"
        }

    @property
    def active_lwe_circles(self) -> dict[str, int]:
        """Return active LWE circles mapped to their O&M Start = Yes counts."""
        return {
            pair.circle: pair.active_sites
            for pair in self.active_pairs
            if pair.project == "LWE"
        }

    @property
    def pair_keys(self) -> frozenset[tuple[str, str]]:
        """Return all active (Project, Circle) pairs."""
        return frozenset((pair.project, pair.circle) for pair in self.active_pairs)


_FOUR_G_SATU_PATTERN = re.compile(r"4\s*g\s+satu(?:ration)?")

CIRCLE_NAME_ALIASES: dict[str, str] = {
    "ODISHA": "OD",
    "ORISSA": "OD",
    "OR": "OD",
    "MADHYA PRADESH": "MP",
    "RAJASTHAN": "RJ",
    "JHARKHAND": "JH",
    "CHHATTISGARH": "CG",
    "CHHATISGARH": "CG",
    "CHATTISGARH": "CG",
    "BIHAR": "BH",
    "TELANGANA": "TL",
    "WEST BENGAL": "WB",
    "UTTAR PRADESH": "UP",
    "MAHARASHTRA": "MH",
    "ANDHRA PRADESH": "AP",
}


def normalize_master_project(value: object) -> str | None:
    """Normalize a master-workbook or RCA Project value to '4G Satu' or 'LWE'."""
    if not isinstance(value, str) or is_blank_value(value):
        return None
    normalized = unicodedata.normalize("NFKC", value).casefold().strip().rstrip(".")
    compact = re.sub(r"[-_\s]+", " ", normalized).strip()
    if compact == "lwe":
        return "LWE"
    if _FOUR_G_SATU_PATTERN.fullmatch(compact) is not None:
        return "4G Satu"
    return None


def normalize_master_circle(value: object) -> str | None:
    """Normalize a Circle value to trimmed uppercase canonical 2-letter code."""
    if value is None or is_blank_value(value):
        return None
    text = unicodedata.normalize("NFKC", str(value)).strip().upper()
    text = re.sub(r"[-_\s]+(4G|LWE)$", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    return CIRCLE_NAME_ALIASES.get(text, text)


def _clean_header(value: object) -> str:
    if value is None:
        return ""
    return unicodedata.normalize("NFKC", str(value)).strip().casefold()


def _locate_columns(columns: list[object]) -> tuple[int, int, int | None, int, str]:
    project_idx: int | None = None
    circle_idx: int | None = None
    site_id_idx: int | None = None
    om_start_idx: int | None = None
    om_start_name: str = ""

    for idx, raw_header in enumerate(columns):
        cleaned = _clean_header(raw_header)
        if not cleaned:
            continue
        if cleaned == "project" and project_idx is None:
            project_idx = idx
        elif cleaned == "circle" and circle_idx is None:
            circle_idx = idx
        elif cleaned in ("btsipid", "site id") and site_id_idx is None:
            site_id_idx = idx
        elif cleaned.startswith("o&m start") and om_start_idx is None:
            om_start_idx = idx
            om_start_name = str(raw_header).strip()

    missing: list[str] = []
    if project_idx is None:
        missing.append("Project")
    if circle_idx is None:
        missing.append("Circle")
    if om_start_idx is None:
        missing.append("O&M Start*")
    if missing:
        raise MasterReferenceError(
            "Master reference workbook is missing required column(s): "
            + ", ".join(missing)
            + "."
        )

    assert project_idx is not None
    assert circle_idx is not None
    assert om_start_idx is not None
    return project_idx, circle_idx, site_id_idx, om_start_idx, om_start_name


def _is_om_yes(value: object) -> bool:
    return isinstance(value, str) and value.strip().casefold() == "yes"


def read_master_reference(
    uploaded_file: BinaryIO,
    *,
    filename: str | None = None,
) -> MasterReferenceBaseline:
    """Read an uploaded Master Reference workbook in memory and extract baseline."""
    original_name = filename
    if original_name is None:
        candidate_name = getattr(uploaded_file, "name", None)
        original_name = (
            candidate_name
            if isinstance(candidate_name, str) and candidate_name
            else "<master reference>"
        )

    original_position: int | None = None
    data: pd.DataFrame | None = None
    selected_sheet: str = ""
    error: ExcelReadError | None = None

    try:
        original_position = uploaded_file.tell()
        uploaded_file.seek(0)
        with pd.ExcelFile(uploaded_file, engine="openpyxl") as workbook:
            if not workbook.sheet_names:
                raise EmptyWorksheetError(
                    f"Workbook '{original_name}' contains no worksheets."
                )
            selected_sheet = (
                "Sheet1"
                if "Sheet1" in workbook.sheet_names
                else workbook.sheet_names[0]
            )
            data = workbook.parse(
                sheet_name=selected_sheet,
                header=0,
                dtype=object,
                keep_default_na=False,
            )
    except ExcelReadError as exc:
        error = exc
    except (
        AttributeError,
        BadZipFile,
        EOFError,
        IndexError,
        InvalidFileException,
        KeyError,
        OSError,
        ParseError,
        TypeError,
        ValueError,
    ) as exc:
        error = ExcelReadError(
            f"Could not read master reference workbook '{original_name}': {exc}"
        )
        error.__cause__ = exc
    finally:
        if original_position is not None:
            try:
                uploaded_file.seek(original_position)
            except (AttributeError, OSError, TypeError, ValueError) as exc:
                error = ExcelReadError(
                    f"Could not restore uploaded file position for "
                    f"'{original_name}': {exc}"
                )

    if error is not None:
        raise error
    if data is None or data.shape == (0, 0):
        raise EmptyWorksheetError(
            f"Worksheet '{selected_sheet}' in '{original_name}' is empty."
        )

    project_idx, circle_idx, site_id_idx, om_start_idx, om_start_name = (
        _locate_columns(list(data.columns))
    )

    total_by_pair: dict[tuple[str, str], int] = {}
    active_by_pair: dict[tuple[str, str], int] = {}
    site_ids_by_pair: dict[tuple[str, str], set[str]] = {}
    site_om_status: dict[str, str] = {}

    for row in data.itertuples(index=False, name=None):
        raw_om_value = row[om_start_idx]
        if _is_om_yes(raw_om_value):
            normalized_om = "Yes"
        elif isinstance(raw_om_value, str) and raw_om_value.strip().casefold() == "no":
            normalized_om = "No"
        elif is_blank_value(raw_om_value):
            normalized_om = ""
        else:
            normalized_om = str(raw_om_value).strip()

        if site_id_idx is not None:
            raw_site_id = row[site_id_idx]
            if not is_blank_value(raw_site_id):
                site_id_norm = str(raw_site_id).strip().casefold()
                if site_id_norm:
                    if site_id_norm not in site_om_status or normalized_om == "Yes":
                        site_om_status[site_id_norm] = normalized_om

        project = normalize_master_project(row[project_idx])
        circle = normalize_master_circle(row[circle_idx])
        if project is None or circle is None:
            continue

        pair_key = (project, circle)
        total_by_pair[pair_key] = total_by_pair.get(pair_key, 0) + 1

        if _is_om_yes(raw_om_value):
            active_by_pair[pair_key] = active_by_pair.get(pair_key, 0) + 1
            if site_id_idx is not None:
                raw_site_id = row[site_id_idx]
                if not is_blank_value(raw_site_id):
                    site_id_text = str(raw_site_id).strip()
                    if site_id_text:
                        site_ids_by_pair.setdefault(pair_key, set()).add(
                            site_id_text
                        )

    total_active_sites = sum(active_by_pair.values())
    if total_active_sites == 0:
        raise MasterReferenceError(
            f"No active 'O&M Start = Yes' rows for '4G Satu' or 'LWE' were "
            f"found in '{original_name}' (column '{om_start_name}')."
        )

    active_pairs = tuple(
        ProjectCircleBaseline(
            project=project,
            circle=circle,
            total_sites=total_by_pair[(project, circle)],
            active_sites=active_count,
            active_site_ids=frozenset(
                site_ids_by_pair.get((project, circle), set())
            ),
        )
        for (project, circle), active_count in sorted(active_by_pair.items())
        if active_count > 0
    )

    return MasterReferenceBaseline(
        filename=original_name,
        sheet_name=selected_sheet,
        om_start_column=om_start_name,
        total_rows=len(data),
        total_active_sites=total_active_sites,
        active_pairs=active_pairs,
        has_site_id_column=site_id_idx is not None,
        site_om_status=site_om_status,
    )
