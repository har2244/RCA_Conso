# Project Status

Last verified: 26 November 2026.

The Streamlit app was cleanly relaunched through `START_APP.bat` on
2026-11-26 after a stale-process signature error; the fresh service signature
was verified and `http://localhost:8501` returned HTTP 200. No source change
was required for that runtime incident.

## Implemented and verified
- Workbook upload, `RCA_Data`-only reading, header review, schema mapping, Project validation, reporting-date filtering, duplicate review and decision-based consolidation, validation findings, and consolidated preview are implemented in the Streamlit application.
- Extra-source-column `Above 98.5` classification is implemented and verified.
- Batch and per-file classification counts are displayed in the Streamlit consolidation report.
- A dedicated automatic-classification summary and expandable conversion audit trail are implemented.
- Pairwise `Final Bucket` and `Bucket - 2` validation is implemented in `src/rca_consolidator/validation/bucket_validator.py`.
- Streamlit bucket reporting includes per-file and batch counts. Each grouped
  finding shows the source filename, Excel row, all 12 standardized values
  from that classified row, and combined mismatch reasons; dates and missing
  values are formatted for readability. Findings remain informational and
  non-blocking.
- Bucket mismatches remain informational; they do not auto-correct values or block consolidation in the current workflow.
- Formatted `RCA_Data` workbook download is implemented in `src/rca_consolidator/export/excel_writer.py` and `src/rca_consolidator/export/excel_formatter.py`.
- Project values `LWE` and `4G Satu` are canonical. Recognized case/spacing/hyphen variants of 4G Saturation normalize automatically on in-memory copies, with a validation audit listing source filename, original/normalized value, and data/Excel row positions.
- Blank Project values are automatically filled as `4G Satu` only when the corresponding authoritative Circle identifies that project; existing values are preserved and unrelated/blank Circle cases remain on the manual resolution path.
- Exported `RCA_Data` uses the requested Calibri 8pt / royal-blue header / white data-row styling, light-gray borders, canonical Row 1 headers, Row 2 data, frozen header, and no striped table rows.

## Interactive exact duplicate review — 26 November 2026
- Exact duplicates are detected batch-wide after O&M Start and positive-outage filters, before reporting-date selection, using all 12 standardized columns including Date and Circle.
- The review appears as soon as schema and Project validation pass and lists each first occurrence and subsequent duplicate with its group ID, role, source filename, original Excel row number, and all 12 standardized values.
- Consolidation is blocked until the user chooses a batch action: remove later duplicates from all groups or keep all occurrences. `Reset Duplicate Decision` clears an active choice, re-blocks consolidation, and remains available after consolidation so the user can re-approve.
- Decisions remain valid when the reporting date changes because duplicate groups cover the full eligible dataset. Upload, header-row, and Project-decision changes still reset them.
- A remove decision preserves each first row and removes later exact matches across all dates; a keep decision retains all occurrences. Results and filter audits report full-dataset duplicate counts separately from the final selected-reporting-date record count.
- Service and CLI callers that omit decisions retain backward-compatible keep-first/remove-later behavior.
- No source workbooks are modified; preview, decision application, and export use in-memory data.

## Project normalization and export styling — 25 November 2026
- The November reference workbook `RCA_Consolidation_Nov_updd___.xlsx` was not found under `C:\Conso`; export styling uses the exact fallback appearance specified in the task.
- Recognized variants are normalized before Project identity validation and consolidation, without requiring approval. The Streamlit validation panel reports the original value, canonical `4G Satu`, source filename, one-based data rows, and Excel row numbers. Circle-based missing-Project assignments are reported separately.
- Export retains the 12 canonical columns in order, starts data on Row 2, freezes at `A2`, and keeps table row striping disabled.

## Filename-scoped mixed Project validation — 26 November 2026
- Project identity validation accepts both canonical values (`4G Satu` and `LWE`) only when the trimmed source workbook basename starts with `RCA_Consolidation_`, case-insensitively.
- The allowance is applied after existing in-memory normalization and Circle-based assignment. Unsupported Project values and unresolved blanks remain invalid; all other filenames keep the strict single-project rule.
- The Streamlit validation report identifies when the mixed canonical Project values were allowed by the filename prefix.

## Dynamic Master Reference & Coverage Summary — 26 November 2026
- Added dynamic Master Site / Project Reference workbook parsing in `src/rca_consolidator/ingestion/master_reference_reader.py` (`Sheet1` or first sheet fallback; dynamic `Project`, `Circle`, `btsIpId`/`Site ID`, and `O&M Start*` column lookup; zero hardcoded circles or site counts).
- Unified `Project`, `Circle`, and `Date` normalization across both the Master Reference parser and `coverage_summary.py` (`normalize_master_project`, `normalize_master_circle` with `CIRCLE_NAME_ALIASES` mapping full state names like `Odisha`/`Madhya Pradesh`/`Chhatisgarh` and `OR` to 2-letter codes `OD`/`MP`/`CG` plus `-4G`/`_4G`/`-LWE`/`_LWE` suffix stripping, and `_parse_calendar_date`). Verified against real `4G_LWE_Data_project.xlsx` and `RCA_Consolidation_Nov_updd____.xlsx` (`24 / 24` complete days across all 13 `(Project, Circle)` pairs).
- Added Date & Circle Coverage Summary in `src/rca_consolidator/reporting/coverage_summary.py` and `app.py` with Start/End date pickers, summary metrics, completely missing dates, date-wise missing circles table, and circle-wise missing dates table (keeping overlapping `MP`/`OD` circles separate for `4G Satu` vs. `LWE`).
- Extended `src/rca_consolidator/export/excel_writer.py` and `excel_formatter.py` to include an optional `Coverage_Summary` worksheet when coverage results exist, while keeping `RCA_Data` strictly unchanged.
- Updated `START_APP.bat` to automatically terminate any existing process listening on port `8501` before launching Streamlit.

## Latest verified test result
- Full pytest: **261 passed**.
- Python compilation: **passed for 81 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.
- Added **Step Navigation Bar, Live Badges & Attention Required Quick-Jump Strip** in `app.py` (organizing the workflow into 4 clickable step tabs — `Step 1: Upload & Setup`, `Step 2: Schema, Project & O&M Check`, `Step 3: Bucket Review & Direct Patch`, `Step 4: Date Filter, Duplicates & Export` — plus `View All Sections (Full Scroll)`, synced with left sidebar navigation buttons, live `✅` / `⚠️` / `⏳` status badges, `"Next Step →"` buttons, high-contrast CSS for both dark-navy sidebar buttons and light main-canvas step tabs, and persistent collapsed `st.file_uploader` mounting so uploaded files and `st.session_state` overrides never reset across tabs).
- Added **Update & Download Uploaded Sheet** (`src/rca_consolidator/export/workbook_patcher.py`, `app.py`): patches only edited cells (`Final Bucket`, `Bucket - 2`, `RCA`, `O&M Start (Yes/No)`, etc.) on an in-memory `BytesIO` copy of the uploaded workbook (`keep_vba=True` for `.xlsm`) while preserving all other dates, rows, extra sheets, formulas, and styles.
- Added **Master-Sheet `O&M Start (Yes/No)` Verification & Reporting** (`src/rca_consolidator/validation/om_start_verifier.py`, `master_reference_reader.py`, `app.py`) with 5 plain-English metric cards (`Total Checked`, `Matched — Active (Yes)`, `Matched — Inactive (No)` highlighted in bold red `#dc2626` when `> 0`, `Mismatches`, `Not in Master`), plain-English site+row callouts (including an explicit warning + expandable site table when Inactive `No` rows are present in consolidation data), progressive disclosure when 0 discrepancies exist, readable findings grid, and explicit `Sync Mismatches with Master Sheet (In-Memory)` / `Reset Sync` controls.
- Added **Full-Workbook Health Summary** in `app.py` running automatically after Schema & Project validation (before Reporting Date selection), reporting per-file Total rows, Date range, Valid/Invalid bucket counts, invalid Date/Outage Min. counts, and `✅ All valid` vs `⚠️ X invalid across N date(s)` with affected dates. **Consolidation Reporting Date** defaults to `All Dates (Full Sheet Scan) — choose a date to consolidate` (showing full-workbook Bucket Validation findings immediately while gating Duplicate Review and Start Consolidation on choosing a specific date), and scopes Bucket Validation + Duplicate Review + Consolidation when a date is chosen.
- Added interactive **Bucket Validation** multi-row editing (Option B via `streamlit-aggrid` `AgGrid` with `✅` / `⚠️` workbook status badges in both the summary table and `Source filename` header checklist filter, cascading Excel-style column header filter menus, `Clear All Filters` button, stateful `Hide Resolved Rows` / `Show Resolved Rows (N)` toggle, multi-step `Undo (N)` history stack capped at 25 snapshots, pinned left `Select` checkboxes, `enableCellTextSelection=True` / `ensureDomOrder=True` for copy/paste, inline editing across all 12 data columns with `agSelectCellEditor` dropdowns on `Final Bucket` and `Bucket - 2`, instant auto-save with live `Error reason` updates including `Valid (Updated)`, bulk `(New Final Bucket, New Bucket - 2, New RCA)` assignment, and `Reset Manual Bucket Edits`, plus `st.data_editor` fallback when `st_aggrid` is absent) backed by in-memory `(source_filename, excel_row_number)` overrides in `st.session_state`.

## Streamlit startup import incident — 23 November 2026
- The current source defines `classify_prepared_file` in `src/rca_consolidator/services/consolidation_service.py`, and `app.py` imports it from that module after placing `C:\Conso\src` first on `sys.path`.
- The browser's ImportError came from a stale Streamlit process: PID 3132 owned port 8501 and started before the service module was updated. A later process did not own that port, so the browser continued to reach the stale listener.
- After stopping the stale listener and starting `C:\Conso\START_APP.bat`, the active port-8501 process (PID 23528) used `C:\Users\Harsh Verma\anaconda3\python.exe`, Python 3.14.6, with working directory `C:\Conso`. The launcher falls back to PATH Python because the project `.venv` is absent.
- With the app's bootstrap path, `rca_consolidator` resolved to `C:\Conso\src\rca_consolidator\__init__.py`, and the service resolved to `C:\Conso\src\rca_consolidator\services\consolidation_service.py`; the helper was present. Only one `rca_consolidator` package directory was found in the workspace.
- Browser verification through the launcher showed the app without an ImportError and successfully validated and consolidated a disposable synthetic workbook. Its one qualifying row displayed detected = 1 and converted = 1, with a successful final result.
- At the time of this 23 November incident, an existing `dta2.xlsx` upload could not proceed because its `4G-Saturation` Project values were unsupported. The 25 November update now normalizes this recognized variant automatically.
- Added a regression test that asserts the helper and package resolve to the workspace source paths.
- `START_APP.bat` is the launcher present in this workspace; `START_RCA_APP.bat` is absent.

## Files directly involved
- `app.py`
- `src/rca_consolidator/validation/bucket_validator.py`
- `src/rca_consolidator/export/excel_formatter.py`
- `src/rca_consolidator/export/excel_writer.py`
- `tests/test_app.py`
- `tests/test_validation/test_bucket_validator.py`
- Detection scans exact `Up Time Bucket` and accepts case-insensitive trimmed `Above 98.5` or `Above 98.5%`.
- Validation and consolidation reuse the same per-file classified DataFrame and audit events.
- `classify_prepared_file` imports successfully from `consolidation_service.py`; Streamlit restarted successfully with system Python because `.venv` is absent.
- Actual `dta1.xlsx` testing found 1,162 source rows with `Above 98.5%`.
- `tests/test_export/test_excel_writer.py`
- `src/rca_consolidator/processing/above_threshold_classifier.py`
- `tests/test_processing/test_above_threshold_classifier.py`
- `tests/test_app.py`
- `tests/test_services/test_consolidation_service.py`

## Limitations
- The bucket mapping has not been re-opened and independently verified against the actual `Final Buckets & Sub Bucket bucketization.xlsx` workbook because it is absent from this workspace.
- Export styling has not been manually compared pixel-for-pixel with the November master workbook.
- `CircleFocused`, `RCA Summary`, and standalone validation-report sheets are not implemented.
- The browser smoke used a disposable synthetic workbook, not the user's real workbook. The historical process's in-memory `sys.path` was not read directly; the active executable and launcher were inspected, and the package paths were verified using the exact `app.py` source-path bootstrap.
