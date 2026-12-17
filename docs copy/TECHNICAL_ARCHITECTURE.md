# Technical Architecture — Legacy Mirror

The canonical architecture description is
[`../docs/technical_architecture.md`](../docs/technical_architecture.md).
The current implementation is not a scaffold:

- Root `app.py` owns Streamlit UI/workflow orchestration and prepends
  `C:\Conso\src` to `sys.path`.
- Implemented package layers include ingestion, processing, validation,
  services, and export. The `ui/`, `reporting/`, and `utils/` directories are
  placeholders; active UI and report rendering have not been moved there.
- `config/column_schema.py` provides the canonical schema and mapping setup.
- `consolidation_service.py` shares prepared/classified in-memory data,
  previews full-dataset duplicates before reporting-date filtering, and
  returns final selected-date results.
- `above_threshold_classifier.py` checks the exact source column
  `Up Time Bucket` for trimmed, case-insensitive `Above 98.5` or
  `Above 98.5%`.
- `bucket_validator.py` checks `Final Bucket` and `Bucket - 2`; findings are
  informational and preserve original values.
- `excel_writer.py` and `excel_formatter.py` generate the formatted
  `RCA_Data` workbook.

Circle/overall summary sheets and standalone validation-report workbook
sheets are not implemented. Processing uses in-memory copies and preserves
uploaded source workbooks.
