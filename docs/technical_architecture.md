# Technical Architecture

The application uses a `src`-based Python package, `rca_consolidator`.
Root-level `app.py` currently owns the Streamlit UI and workflow orchestration
and prepends `C:\Conso\src` to `sys.path`. Implemented core package layers are
ingestion, processing, validation, services, and export. The package
directories `ui/`, `reporting/`, and `utils/` are placeholders rather than
active implementation layers. `config/column_schema.py` provides the current
canonical schema and mapping setup; other configuration modules are not
implemented as active centralized runtime settings.

The `tests/` tree contains active AppTest, unit, service, and export tests
grouped by layer. The `scripts/run_real_workbook_test.py` script provides a
standalone service runner. Keep business logic independently testable and
separate from UI and Excel-format concerns.

Implemented areas include Excel ingestion, header detection, column mapping,
schema validation, Project validation/normalization, DataFrame cleaning,
cell-level validation, pairwise bucket validation, conditional classification,
record filtering, full-dataset duplicate review, consolidation orchestration,
and formatted `RCA_Data` workbook export.

Implemented module areas include `ingestion/`, `processing/`,
`validation/bucket_validator.py`, `export/excel_formatter.py`,
`export/excel_writer.py`, and `services/consolidation_service.py`.

Circle summary sheets and standalone workbook reporting sheets are not
implemented.

`processing/above_threshold_classifier.py` evaluates the exact source column
`Up Time Bucket` after approved mappings and before record filtering. It
accepts trimmed, case-insensitive `Above 98.5` and `Above 98.5%`; the service
and UI expose batch and per-file classification counts and audit details.

`services/consolidation_service.py` provides `classify_prepared_file` so
validation and consolidation share the same classified in-memory DataFrame and
audit rather than independently classifying a workbook. Duplicate preview is
for the full eligible dataset (after O&M/outage filters and before reporting
date); final records are then filtered to the selected date.

The export writes only the canonical 12-column `RCA_Data` worksheet. It does
not yet produce CircleFocused/RCA Summary sheets or a standalone validation
report workbook. The coded bucket mapping has not been independently checked
against its missing reference workbook.
