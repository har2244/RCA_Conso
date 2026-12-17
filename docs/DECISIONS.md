# Decisions

| ID | Decision | Status |
|---|---|---|
| D-010 | Validate Final Bucket + Bucket - 2 as a pair | Implemented; reference mapping not independently verified |
| D-011 | Do not automatically correct bucket mismatches | Implemented |
| D-012 | Format the exported RCA_Data worksheet consistently | Implemented; master-workbook comparison pending |
| D-014 | Bucket mismatch workflow | Informational reporting only; no blocking or explicit approval implemented |
| D-015 | Conditional Above 98.5 classification | Implemented: exact trimmed extra-column match, all classification fields blank, assign BSNL Media / Fluctuation / Fluctuation |
| D-016 | Above 98.5 batch audit integration | Implemented; batch audit is returned by consolidation and UI derives from per-file audits only for stale cached results |
| D-017 | Above 98.5 percentage suffix | Implemented: accept `Above 98.5` and `Above 98.5%`, case-insensitively after trimming |
| D-018 | Shared Above 98.5 validation/consolidation classification | One prepared classified DataFrame and audit are reused by the validation report and consolidation |
| D-019 | Canonical Project identifiers and known 4G variants | Implemented: canonical values are `LWE` and `4G Satu`; recognized case/spacing/hyphen variants normalize in memory without approval and are listed with source and row positions |
| D-020 | RCA_Data export presentation | Implemented: Row 1 header, data from Row 2, Calibri 8pt, `#4472C4` header, white data rows, thin light-gray borders, frozen header, and no striped table rows |
| D-021 | Interactive exact-duplicate review | Implemented: detect across all dates after O&M/outage filters and before reporting-date selection, using all 12 columns including Date and Circle; Streamlit offers batch remove/keep plus a reset control; keep-first/remove-later remains the no-decision service/CLI default |
| D-022 | Filename-scoped mixed Project values | Implemented: only trimmed, case-insensitive `RCA_Consolidation_` basenames may contain both canonical Projects; unknown or unresolved values remain invalid and other workbooks retain the single-project rule |
| D-023 | Bucket Validation row context | Implemented: grouped informational findings show source filename, Excel row, all 12 standardized values, and combined reasons; missing values and dates are formatted for readability |
| D-024 | Full-dataset duplicate approval reset | Implemented: decisions apply to the full eligible batch, persist across reporting-date changes, and can be cleared before or after consolidation to require re-approval |
| D-025 | Dynamic Master Reference & Coverage Summary | Implemented: derive active `(Project, Circle)` pairs and `O&M Start = Yes` counts dynamically from an uploaded master workbook (zero hardcoded circles), evaluate `[start_date, end_date]` coverage per `(Project, Circle)` pair, and export optional `Coverage_Summary` sheet alongside `RCA_Data` |
| D-026 | Interactive Bucket Validation editing & bulk update | Implemented: Option B `streamlit-aggrid` (`AgGrid`) findings grid with built-in Excel-style column header filters, header/row selection checkboxes, in-cell `agSelectCellEditor` dropdowns for `Final Bucket` and `Bucket - 2`, instant inline auto-save with live `Error reason` updates, bulk assignment, and `Reset Manual Bucket Edits` strictly in memory via `(source_filename, excel_row_number)` overrides (with `st.data_editor` fallback if `st_aggrid` is absent) |
| D-027 | Up-front Reporting Date & date-scoped Bucket Validation | Implemented: in `app.py`, `Consolidation Reporting Date` selection runs immediately after Schema & Project validation; Bucket Validation (summary counts, `Source filename` checklist labels, and AG Grid findings) and Duplicate Review are scoped to the selected reporting date (`filter_rca_records`) while preserving original Excel row numbers for overrides |
| D-028 | Master-Sheet O&M Start verification & explicit override | Implemented: `om_start_verifier.py` cross-verifies uploaded RCA `Site ID` + `O&M Start (Yes/No)` against `MasterReferenceBaseline.site_om_status` without silently mutating data; `app.py` surfaces metrics, per-file counts, and filterable findings with explicit in-memory approval (`Apply Master O&M Start Values to Mismatched Rows (In-Memory)`) and `Reset O&M Start Overrides` |
| D-029 | In-place uploaded workbook patching (`Update & Download`) | Implemented: `workbook_patcher.py` (`patch_uploaded_workbook_bytes`) applies only approved `(bucket_overrides, om_start_overrides)` cells at their exact `excel_row_number` in `RCA_Data` on an in-memory `BytesIO` copy (preserving all other rows, dates, extra sheets, formulas, macros, and styles) |

## Current interpretation

D-021 and D-024 describe the current duplicate workflow: review is performed
across all eligible dates before selected-reporting-date filtering; uploaded
content, header-row, and Project-decision changes reset the choice, while a
reporting-date change does not. When groups exist, only the batch Remove and
Keep decisions approve consolidation; Reset clears an active choice. Service
callers without interactive decisions retain keep-first/remove-later behavior.

D-010 and D-014 also remain in force: bucket mismatches are informational and
non-blocking, but the mapping has not been independently confirmed against its
reference workbook.
