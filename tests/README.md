# Tests

This is an active pytest suite, not a reserved scaffold. It contains
Streamlit `AppTest` coverage and focused unit/service tests for ingestion,
processing, validation, consolidation, and Excel export.

- `test_app.py` — Streamlit workflow, validation reports, duplicate decisions,
  and result rendering.
- `test_ingestion/` — workbook intake, sheet selection, and header detection.
- `test_processing/` — cleaning, classification, filtering, and duplicate
  handling.
- `test_validation/` — schema, Project, cell-value, and bucket validation.
- `test_services/` — service orchestration and audit behavior.
- `test_export/` — schema and Excel formatting/output checks.
- `test_reporting/` — reserved; standalone summary/report output is not yet
  implemented.

Latest full verification: **234 passed** on 2026-11-26. Python compilation
also passed for 73 files across `app.py`, `src`, `config`, `scripts`, and
`tests`.
