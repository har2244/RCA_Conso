# RCA Consolidation System

Streamlit application for validating and consolidating telecom Root Cause
Analysis (RCA) workbooks received from multiple circles.

## Status

The implemented workflow reads `RCA_Data`, validates schema and Project
identity, reports bucket findings and full-dataset duplicates, filters output
to a selected reporting date, and provides an in-memory formatted Excel
download.

## Directory responsibilities

- `src/rca_consolidator/ui/` — placeholder; active Streamlit presentation is
  currently in root `app.py`.
- `src/rca_consolidator/ingestion/` — workbook intake and worksheet selection.
- `src/rca_consolidator/processing/` — mapping, cleaning, filtering,
  deduplication, and consolidation.
- `src/rca_consolidator/validation/` — schema, Project, bucket, and data
  validation and correction-review boundaries.
- `src/rca_consolidator/reporting/` — placeholder; report rendering is
  currently in `app.py`. Circle/overall summary workbook sheets are not
  implemented.
- `src/rca_consolidator/export/` — formatted Excel workbook generation.
- `src/rca_consolidator/services/` — application workflow orchestration.
- `src/rca_consolidator/utils/` — placeholder.
- `config/` — `column_schema.py` provides the canonical columns and mapping
  setup.
- `templates/` — reserved for workbook templates.
- `data/` — reserved for input, processed, output, and archived files.
- `logs/` — reserved for runtime logs.
- `tests/` — active pytest and Streamlit AppTest suite.
- `docs/` — project overview, architecture, planned business rules, and data
  dictionary.

See [AI_START_HERE.md](AI_START_HERE.md) for the cross-assistant handoff,
[docs/AI_PROJECT_CONTEXT.md](docs/AI_PROJECT_CONTEXT.md) for the detailed file
map, and [docs/technical_architecture.md](docs/technical_architecture.md) for
layer boundaries.

## Current application scope

The application reads only `RCA_Data`, validates the 12 mandatory columns,
normalizes recognized `4G Satu` / `4G Saturation` Project variants in memory,
and allows mixed `4G Satu` + `LWE` values only when the trimmed workbook
basename starts with `RCA_Consolidation_` (case-insensitive). Conditional
`Above 98.5` classification and non-blocking pairwise bucket validation are
implemented.

Exact duplicate review runs across all eligible dates after O&M Start = Yes
and positive Outage Min. filtering, before selected-date filtering. The key is
all 12 standardized columns, including Date. Users choose batch Remove, Keep,
or Reset; consolidation is blocked while duplicate groups lack a decision.
The final output remains filtered to the selected reporting date.

The formatted `RCA_Data` download has a filterable Excel Table, frozen
header, Calibri 8pt, blue header, borders, and no striped rows. Circle/overall
summary sheets and standalone validation-report workbook sheets are not
implemented.

## Development metadata

`requirements.txt` lists runtime and test dependencies; `pyproject.toml`
provides package and pytest configuration. The workspace uses local Anaconda
Python without a project `.venv`; launch with `START_APP.bat` from `C:\Conso`
to serve `http://localhost:8501`. On 2026-11-26, **234 pytest tests passed**
and compilation passed for **73 Python files** across `app.py`, `src`,
`config`, `scripts`, and `tests`.
