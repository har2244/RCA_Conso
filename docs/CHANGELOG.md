# Changelog

## 2026-12-03 — High-Contrast CSS for Sidebar & Main-Canvas Navigation Buttons
- Styled inactive `section[data-testid="stSidebar"]` secondary buttons with a translucent slate fill (`rgba(255, 255, 255, 0.10)`), crisp `#ffffff` text (including inner `<p>`, `<span>`, `<div>`), subtle border (`rgba(255, 255, 255, 0.22)`), and hover state, plus `#2563eb` active primary buttons so sidebar labels are readable against `#10233f`.
- Styled main-canvas (`.main` / `section[data-testid="stMain"]`) secondary buttons with `#0f172a` text on `#f8fafc` (`#e2e8f0` hover) and primary buttons with `#ffffff` text on `#1d5680` (`#12345a` hover).
- Verification: `python -W error -m py_compile app.py` passed; `python -m pytest -q -k test_app` passed (**43 passed**, 218 deselected).

## 2026-12-03 — Clickable Step Navigation Bar, Live Badges & Attention Quick-Jump Strip
- Replaced deep single-page scrolling in `app.py` with a 4-step clickable **Step Navigation Bar** (`Step 1: Upload & Setup`, `Step 2: Schema, Project & O&M Check`, `Step 3: Bucket Review & Direct Patch`, `Step 4: Date Filter, Duplicates & Export`) plus `View All Sections (Full Scroll)`, synced bi-directionally with the left sidebar navigation buttons (`active_workflow_view` in `st.session_state`).
- Added live `✅` / `⚠️` / `⏳` status badges on every step tab (reflecting Schema/Project approvals, `O&M Start` mismatches, Bucket Validation error counts, and Duplicate/Export readiness), an **Attention Required** quick-jump strip right below the Hero banner when issues exist, and `"Next Step →"` buttons at the bottom of each step.
- Kept `st.file_uploader` widgets mounted inside a collapsed expander when viewing Steps 2–4 so uploaded files and all `st.session_state` overrides persist seamlessly across tab switches.
- Updated `tests/test_app.py` with `test_step_navigation_live_badges_and_session_state_persistence` and `"View All Sections (Full Scroll)"` helpers.
- Verification: full pytest **261 passed**; `py_compile` passed for **81 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-12-03 — Update & Download Uploaded Workbook (In-Memory Cell Patcher)
- Added `src/rca_consolidator/export/workbook_patcher.py` (`patch_uploaded_workbook_bytes`) using `openpyxl` on a `BytesIO` copy (`keep_vba=True` for `.xlsm`) to patch only overridden cells at their exact `excel_row_number` in `RCA_Data` while leaving all other rows, dates, columns, extra worksheets, formulas, and styles untouched.
- Added **Update & Download Uploaded Sheet** controls in `app.py` inside the Bucket Validation section (single-file `Download Updated <filename> (N row(s) updated)` or multi-file workbook selector) while keeping the existing **Consolidation Reporting Date → Start Consolidation** flow untouched.
- Added unit and `AppTest` coverage in `tests/test_export/test_workbook_patcher.py` and `tests/test_app.py`.
- Verification: full pytest **260 passed**; `py_compile` passed for **81 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-12-03 — Highlight Inactive (No) Sites in Red & Add Plain-English Exclusion Note
- Styled `Matched — Inactive (No)` in bold red (`#dc2626`) in **O&M Start Master Verification** (`app.py`) whenever `matched_no > 0`.
- Added an explicit warning callout (`⚠️ Note: X site(s) (Y row(s)) are NOT marked O&M Start = Yes in your Master sheet...`) plus an expandable `View Inactive (No) sites` table and updated the zero-discrepancy banner text (`✅ No Master vs. File discrepancies found (X Active / Yes rows ready; Y Inactive / No rows will be excluded).`).
- Updated `tests/test_app.py`; `py_compile` passed for `app.py` and full `pytest` passed **258 tests**.

## 2026-12-03 — Plain-English O&M Start Verification UI & Progressive Disclosure
- Simplified **O&M Start Master Verification** in `app.py` to 5 plain-English metric cards (`Total Checked`, `Matched — Active (Yes)`, `Matched — Inactive (No)`, `Mismatches`, `Not in Master`), added distinct site + row plain-English mismatch/missing-site callout sentences, and switched status labels in the findings grid to `"No in Master, Yes in File"`, `"Yes in Master, No/Blank in File"`, and `"Not in Master"`.
- Added progressive disclosure when `mismatches == 0` and `not_in_master == 0` (green confirmation banner, collapsed `View per-file breakdown` expander, and hidden sync/reset buttons when not needed) alongside `Sync Mismatches with Master Sheet (In-Memory)` and `Reset Sync`.
- Updated `tests/test_app.py` (`test_om_start_master_verification_and_explicit_approval_before_consolidation`, `test_om_start_zero_mismatch_shows_clean_banner_and_hides_sync_buttons`); full pytest **258 passed**, `py_compile` passed for `app.py`.

## 2026-12-03 — Master-Sheet O&M Start (Yes/No) Verification & Explicit In-Memory Overrides
- Extended `MasterReferenceBaseline` in `src/rca_consolidator/ingestion/master_reference_reader.py` to build a normalized `Site ID -> O&M Start` lookup (`site_om_status`, `has_site_id_column`).
- Added `src/rca_consolidator/validation/om_start_verifier.py` (`verify_om_start_against_master`, `apply_om_start_overrides`) to classify rows into `Matched (Yes)`, `Matched (No)`, `Mismatch — Master is Yes, Uploaded is No/Blank`, `Mismatch — Master is No, Uploaded is Yes`, and `Site ID Not Found in Master Sheet`.
- Integrated **O&M Start Master Verification** in `app.py` with batch metrics, per-file table, filterable findings grid, `Apply Master O&M Start Values to Mismatched Rows (In-Memory)` button, and `Reset O&M Start Overrides` stored in `st.session_state` by `(source_filename, excel_row_number)`.
- Added unit and `AppTest` coverage in `tests/test_validation/test_om_start_verifier.py` and `tests/test_app.py`.
- Verification: full pytest **257 passed**; `py_compile` passed for **79 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-27 — Immediate Full-Workbook Health Summary & All-Dates Bucket Scan
- Added `_render_full_workbook_health_summary` in `app.py` running automatically right after Schema & Project validation (before Reporting Date selection), displaying per-file Total rows, Date range, Valid records, Invalid bucket records, blank/invalid Date & Outage Min. counts, and `✅ All valid` vs `⚠️ X invalid across N date(s)` with affected error dates.
- Updated **Consolidation Reporting Date** so the default `"All Dates (Full Sheet Scan) — choose a date to consolidate"` option immediately renders full-workbook Bucket Validation findings for inspection/editing while gating Duplicate Review and Start Consolidation until a specific reporting date is selected; choosing a date scopes Bucket Validation, Duplicate Review, and Consolidation to that date while keeping `(source_filename, excel_row_number)` overrides in `st.session_state`.
- Updated `test_reporting_date_up_front_scopes_bucket_validation_to_selected_date` in `tests/test_app.py`.
- Verification: full pytest **254 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-27 — Up-front Consolidation Reporting Date & date-scoped Bucket Validation
- Moved **Consolidation Reporting Date** selection in `app.py` immediately after Schema & Project validation (before Bucket Validation and Duplicate Review); until a date is chosen, Bucket Validation is deferred with a clear prompt.
- Updated `_bucket_validation_for_file` and `_render_bucket_validation` in `app.py` to filter records to the selected reporting date (`filter_rca_records`, respecting `O&M Start = Yes` and `Outage Min. > 0`) while remapping findings back to original one-based Excel row numbers so `(source_filename, excel_row_number)` overrides and `AgGrid` refresh cleanly when changing dates.
- Updated `AppTest` cases in `tests/test_app.py` and added `test_reporting_date_up_front_scopes_bucket_validation_to_selected_date`.
- Verification: full pytest **254 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-27 — Source filename status label normalization & multi-step Undo
- Extracted `_build_file_status_labels` in `app.py` (normalizing filenames with `.strip()`) and updated `_displayLabel` in `_excel_checklist_filter_jscode` to match trimmed keys (`this.labelMap[val] || this.labelMap[trimmed] || val`) so newly resolved workbooks display `✅ <filename> (<N> valid)` inside the `Source filename` header checklist.
- Added multi-step `Undo (N)` history (`bucket-undo-stack-{upload_key}`, capped at 25 snapshots) via `_push_bucket_undo_snapshot` before inline cell edits/pastes and `Apply to Selected Rows` bulk updates, with an `Undo` button right next to `Clear All Filters` / `Hide Resolved Rows` that restores the prior overrides snapshot and increments `bucket-aggrid-ver-{upload_key}`.
- Added `test_source_filename_status_labels_and_multi_step_undo` in `tests/test_app.py`.
- Verification: full pytest **253 passed**; `py_compile` passed for `app.py` and **77 Python files**.

## 2026-11-27 — Cascading header filters, Clear All Filters, and Hide/Show Resolved Rows toggle
- Updated `_excel_checklist_filter_jscode` in `app.py` so header checklist filters cascade dynamically across all other active column filters (`getFilterModel` / `getFilterInstance` with `forEachNodeAfterFilter` fallback).
- Added a `Clear All Filters` button right above the Bucket Validation grid (bumping `bucket-aggrid-ver-{upload_key}` to reset all active AG Grid header filters in one click) alongside a stateful `Hide Resolved Rows` / `Show Resolved Rows (N)` toggle (`bucket-hide-resolved-toggle-{upload_key}`).
- Added `AppTest` coverage in `tests/test_app.py` for cascading filter JS, hiding/showing resolved rows, and `Clear All Filters`.
- Verification: full pytest **252 passed**; `py_compile` passed for `app.py` and **77 Python files**.

## 2026-11-27 — Bucket Validation status badges (`✅`/`⚠️`), copyable cells, and all-column inline editing
- Added `✅ All valid (N valid)` and `⚠️ X invalid of Y total (Z valid)` status formatting in the Bucket Validation summary table and live status labels in the `Source filename` AgGrid header checklist filter (`✅ filename (N valid)` / `⚠️ filename (Z valid, X invalid)`), while still filtering by the underlying `Source filename`.
- Enabled `enableCellTextSelection=True` and `ensureDomOrder=True` on `AgGrid` for cell text selection and `Ctrl+C` / `Ctrl+V` copy-paste, and expanded `_OVERRIDE_COLUMNS` in `src/rca_consolidator/validation/bucket_validator.py` and inline editing in `app.py` to all 12 `MANDATORY_COLUMNS` (keeping `Source filename`, `Excel row number`, and `Error reason` read-only).
- Added regression tests in `tests/test_app.py` for status badges, `AgGrid` `selected_rows` coercion/versioned reload, and general-column inline edits flowing into consolidated output.
- Verification: full pytest **251 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-27 — Option B AgGrid Bucket Validation table (header filters, checkboxes & inline dropdowns)
- Installed `streamlit-aggrid` (`1.2.1.post2`) and added `streamlit-aggrid` to `requirements.txt`.
- Replaced the 6 separate `st.multiselect` filter boxes in `app.py` with `st_aggrid.AgGrid` using `GridOptionsBuilder` (`filter=True, floatingFilter=False, sortable=True, resizable=True`) so all column filtering happens directly in column header menus, with multi-row + header checkbox selection (`headerCheckboxSelectionFilteredOnly=True`) and `agSelectCellEditor` in-cell dropdowns on `Final Bucket` and `Bucket - 2` (plus a clean `st.data_editor` fallback when `st_aggrid` is absent).
- Preserved instant inline auto-save, live `Error reason` re-evaluation (`Valid (Updated)` / `Hide Resolved Rows`), stable row ordering by `(Source filename, Excel row number)`, Bulk Update Selected Rows, and `Reset Manual Bucket Edits`.
- Verification: full pytest **249 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-27 — Bucket Validation multi-column filters, in-cell dropdowns & instant auto-save
- Added `evaluate_bucket_pair` and `get_all_sub_bucket_options` in `src/rca_consolidator/validation/bucket_validator.py`.
- Upgraded the Bucket Validation findings editor in `app.py` with 6 Excel-style `st.multiselect` column filters (`Source filename`, `Project`, `Circle`, `Final Bucket`, `Bucket - 2`, `Error reason`), in-cell `SelectboxColumn` dropdowns for both `Final Bucket` and `Bucket - 2`, and instant auto-save on inline cell edits that immediately updates `Error reason` (`Valid (Updated)` when resolved, or the new exact error message when invalid) alongside a `Hide Resolved Rows` button.
- Added unit and `AppTest` coverage in `tests/test_validation/test_bucket_validator.py` and `tests/test_app.py`.
- Verification: full pytest **249 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-27 — Interactive Bucket Validation multi-row editor & bulk update
- Added `get_allowed_bucket_options` and `apply_bucket_overrides` in `src/rca_consolidator/validation/bucket_validator.py` to expose the valid `Final Bucket -> Bucket - 2` mapping and apply in-memory `(Final Bucket, Bucket - 2, RCA)` overrides by Excel row without modifying source workbooks.
- Replaced the read-only Bucket Validation findings table in `app.py` with an interactive `st.data_editor` featuring a leading `Select` checkbox column, `Source filename` / `Error reason` filters, `Select All Shown` / `Clear Selection` buttons, editable `Final Bucket`, `Bucket - 2`, and `RCA` columns, and read-only provenance columns.
- Added the **Bulk Update Selected Rows** bar (`New Final Bucket`, dynamically filtered `New Bucket - 2`, optional `New RCA`, `Apply to Selected Rows`, `Save Inline Edits`, and `Reset Manual Bucket Edits`) persisted in `st.session_state` so edits immediately re-run bucket validation and flow into consolidated `RCA_Data` and Excel export.
- Added unit and `AppTest` coverage in `tests/test_validation/test_bucket_validator.py` and `tests/test_app.py`.
- Verification: full pytest **247 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-26 — Consolidation Reporting Date quick-select and result header
- Enhanced the **Consolidation Reporting Date** section in `app.py` right above **Start Consolidation** to list unique valid calendar dates present across the validated batch with row counts, provide a quick-select dropdown synced to the `st.date_input` picker, show matching row counts for the chosen date, and keep **Start Consolidation** disabled until a date is selected.
- Added `**Reporting Date:**` prominently to the **Consolidated RCA_Data** results header in `app.py`, while keeping the Step 2 Coverage Summary date-range pickers independent.
- Added multi-date filtering tests in `tests/test_app.py` and `tests/test_services/test_consolidation_service.py`.
- Verification: full pytest **245 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-26 — Coverage Circle/Project normalization fix & launcher port cleanup
- Fixed `(Project, Circle)` coverage mismatch in `src/rca_consolidator/ingestion/master_reference_reader.py` and `src/rca_consolidator/reporting/coverage_summary.py` by mapping full circle names and aliases (`CIRCLE_NAME_ALIASES`, including `Chhatisgarh` -> `CG`, `OR`/`Odisha`/`Orissa` -> `OD`, `Madhya Pradesh` -> `MP`), stripping `-4G`/`_4G`/`-LWE`/`_LWE` suffixes, and hardening `normalize_master_project` and `_parse_calendar_date` across both the Master Reference baseline and uploaded RCA datasets. Verified against real `4G_LWE_Data_project.xlsx` and `RCA_Consolidation_Nov_updd____.xlsx` (`24 / 24` complete days across all 13 pairs).
- Updated `START_APP.bat` to terminate any existing process listening on port `8501` via PowerShell before launching Streamlit.
- Added regression coverage in `tests/test_reporting/test_coverage_summary.py`.
- Verification: full pytest **242 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-26 — Dynamic Master Reference Upload & Missing Date/Circle Coverage Summary
- Added `src/rca_consolidator/ingestion/master_reference_reader.py` to dynamically parse uploaded Master Site / Project Reference workbooks (`Sheet1` or first sheet fallback, dynamic `Project`, `Circle`, `btsIpId`/`Site ID`, and `O&M Start*` column detection, `4G Satu` / `LWE` normalization, and `O&M Start = Yes` filtering with zero hardcoded circle lists).
- Added `src/rca_consolidator/reporting/coverage_summary.py` and `extract_coverage_dataset` in `src/rca_consolidator/services/consolidation_service.py` to evaluate daily `(Project, Circle)` coverage across a user-selected `[start_date, end_date]` range, keeping overlapping circles (`MP`, `OD`) separate for `4G Satu` vs. `LWE`.
- Integrated Step 1 (Master Reference Workbook Uploader with Clear/Replace & baseline metrics/table) and Step 2 (Date & Circle Coverage Summary with date-range pickers, metrics, completely missing dates, date-wise table, and circle-wise table) into `app.py`.
- Extended `src/rca_consolidator/export/excel_writer.py` and `excel_formatter.py` to include a styled `Coverage_Summary` sheet when coverage results exist, leaving `RCA_Data` strictly unchanged.
- Added unit, export, and `AppTest` tests in `tests/test_ingestion/test_master_reference_reader.py`, `tests/test_reporting/test_coverage_summary.py`, `tests/test_export/test_excel_writer.py`, and `tests/test_app.py`.
- Verification: full pytest **241 passed**; `py_compile` passed for **77 Python files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-26 — Project context and handoff documentation synchronized
- Updated the root handoff, README, canonical AI context, architecture,
  business rules, project status, decisions, test guide, and legacy context
  copies to match the verified implementation.
- Recorded the verified baseline: 234 pytest tests passed and 73 Python files
  compiled across `app.py`, `src`, `config`, `scripts`, and `tests`.
- Clarified that older dated entries describe behavior at that time. In
  particular, the 25 November duplicate-review entry is superseded: current
  duplicate review is full-dataset and reporting-date changes do not reset the
  active decision. Earlier export notes about banded fills are also historical;
  current exported tables have striping disabled.
- Documentation-only change; no Python source, tests, or workbooks changed.

## 2026-11-26 — Full-dataset duplicate review and decision reset
- Moved exact-duplicate detection to the full eligible batch after O&M Start =
  Yes and positive Outage Min. filtering, before reporting-date selection.
  Date remains part of the 12-column key, so identical records on different
  dates remain distinct.
- The review now appears after schema and Project validation, before the
  reporting-date picker. Duplicate decisions apply across the full batch and
  persist when the selected output date changes.
- Added `Reset Duplicate Decision` to clear an active choice before or after
  consolidation; unresolved groups block a new consolidation run.
- Separated full-dataset duplicate detected/removed/kept metrics from the
  selected-date final record count. Service and CLI callers without explicit
  decisions retain keep-first/remove-later behavior.
- Added processing, service, and AppTest coverage for multi-date detection,
  date-sensitive keys, selected-date output, decision persistence, and reset.
- Verification: full pytest **234 passed**; `py_compile` passed for **73 Python
  files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-26 — Expanded Bucket Validation row context
- Expanded each grouped Bucket Validation finding to include the full
  standardized row, keeping Date, Site ID, and Site Name near the front beside
  source filename and Excel row provenance.
- Multiple findings for one row remain grouped with reasons joined by `; `;
  dates are rendered as `YYYY-MM-DD` and missing values as a placeholder.
- Kept bucket matching, correction behavior, and informational/non-blocking
  status unchanged.
- Added AppTest coverage for all displayed columns, row context, missing-value
  formatting, and combined reasons, plus a validator regression for shared row
  provenance and input immutability.

## 2026-11-26 — Filename-scoped mixed Project validation
- Allowed a workbook to contain both canonical Project values (`4G Satu` and
  `LWE`) only when its trimmed basename starts with `RCA_Consolidation_`,
  case-insensitively.
- Applied the allowance after the existing in-memory normalization and
  Circle-based assignment. Unsupported Projects and unresolved blanks remain
  invalid, and all other filenames keep the strict single-project rule.
- Added a Streamlit informational note for accepted mixed-project workbooks.
- Verification: full pytest **228 passed**; `py_compile` passed for **73 Python
  files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-25 — Interactive exact duplicate review and approval
- Added batch-wide duplicate grouping after reporting-date, O&M Start, and
  positive-outage filters, preserving the existing exact-match definition over
  all 12 standardized columns including Circle.
- Added a pre-consolidation Streamlit review with each group's first occurrence
  and subsequent matches, source filename, original Excel row, and all 12
  standardized values. Only two top-level buttons are provided: remove later
  duplicates from all groups or keep all occurrences; consolidation remains
  blocked until one is clicked.
- Added decision-based removal/retention and audit counts for detected,
  removed, and kept duplicate rows and the final record count. Omitted
  decisions in service/CLI use retain the existing keep-first/remove-later
  behavior.
- Duplicate decisions reset when uploaded content, selected header rows,
  Project decisions, or reporting date change. Uploaded workbooks remain
  unmodified; processing operates on in-memory copies.
- Verification: full pytest **218 passed**; `py_compile` passed for **73 Python
  files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-25 — Automatic 4G Project normalization and export styling
- Made `LWE` and `4G Satu` the canonical Project identifiers. Recognized
  4G Saturation/Satu case, spacing, and hyphen variants normalize on in-memory
  copies without approval; the validation report lists the source filename,
  original and normalized values, and data/Excel row positions.
- Circle-based assignment now fills blank Project values with `4G Satu` for
  recognized 4G Circle values while preserving existing values and keeping
  unrelated/blank Circle cases on the manual resolution path.
- Updated exported `RCA_Data` presentation to Calibri 8pt, a royal-blue Row 1
  header, white data rows, thin light-gray borders, centered values except left
  aligned RCA, appropriate date/text/numeric formats, and no striped table
  rows. Headers remain on Row 1 and data starts on Row 2.
- The reference workbook `RCA_Consolidation_Nov_updd___.xlsx` was not present
  in the workspace; styling follows the requested fallback appearance.
- Verification: full pytest **206 passed**; `py_compile` passed for **73 Python
  files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

## 2026-11-23 — Diagnosed recurring Streamlit startup ImportError
- Confirmed `classify_prepared_file` exists in the service module imported by `app.py`; no source symbol mismatch or duplicate package directory was found.
- Root cause: Streamlit PID 3132, started at 12:58:11 before the service module update at 15:46:50, continued to own port 8501. PID 23436, started later, did not own that port, so the browser kept displaying the stale process's ImportError. Stopping the old listener and relaunching with `START_APP.bat` fixed the actual browser runtime; no production implementation change was needed.
- The new listener (PID 23528, started at 15:55:56) used Anaconda Python 3.14.6 at `C:\Conso`. The launcher-equivalent app bootstrap prepends `C:\Conso\src`; imports resolved to the workspace package and service files. A plain `python -c import ...` from the project root does not find this src-based package unless the app bootstrap or `PYTHONPATH=src` is applied. This workspace has `START_APP.bat`, not `START_RCA_APP.bat`, and no `.venv`.
- Added `test_classification_helper_imports_from_workspace_package` to verify the helper and package paths.
- An existing `dta2.xlsx` upload rendered validation but was blocked because its Project values were unsupported. A disposable synthetic workbook then completed validation and consolidation and displayed one detected/converted record.
- Verification: full pytest **196 passed**; Python compilation passed for `app.py`, `src`, `config`, `scripts`, and `tests`.
- Files updated for this verification: `tests/test_app.py`, `docs/PROJECT_STATUS.md`, `docs/CHANGELOG.md`, `AI_START_HERE.md`, and `README_AI_HANDOFF.md`.

## 2026-11-23 — classify_prepared_file startup import verification
- Verified `classify_prepared_file` is defined in `src/rca_consolidator/services/consolidation_service.py` and imported by `app.py` from that module. A plain Python process needs the app's `src` path bootstrap (or an equivalent `PYTHONPATH`) before importing this src-based package.
- No renamed/moved symbol or circular import was present in the current source. Earlier direct-import and HTTP checks had not established which process owned port 8501; the later process trace identified the stale listener, and replacing that listener resolved the browser error.
- Added an explicit import regression test.
- Verification: 195 pytest tests passed; Python compilation passed.
- Environment: project `.venv` is absent, so startup used system Python 3.14.6 and Streamlit 1.58.0.

## 2026-11-23 — Classifier signature and shared validation result
- Verified `classify_above_985_records(dataframe, *, source_filename, header_row)` as the canonical signature; the reported TypeError was not reproducible against the current imported module.
- Added `classify_prepared_file` so the validation report and consolidation reuse the same classified DataFrame and per-file audit instead of classifying separately.
- Bucket validation now validates that shared classified copy, avoiding missing-bucket findings for qualifying rows.
- Added regressions for metadata invocation, validation UI behavior, preserved audit attribution, and single conversion-event reuse.
- Verification: 194 pytest tests passed; Python compilation passed.

## 2026-11-23 — Above 98.5 percentage-suffix support
- Updated the `Up Time Bucket` matcher to accept exact trimmed, case-insensitive `Above 98.5` or `Above 98.5%`.
- Numeric values, `Below 98.5%`, and range categories remain non-matches.
- Detailed audit trigger values and reasons preserve the original suffix.
- Verified the actual `dta1.xlsx` workbook: 1,162 records contain supported `Above 98.5%` values; dynamic eligible/converted counts require all three classification fields to be blank.
- Verification: 193 pytest tests passed; Python compilation passed.

## 2026-11-23 — Real-workbook detection and audit trail repair
- Narrowed detection to the exact source header `Up Time Bucket`.
- Confirmed stage tracing: the header and values remain present after reading and mapping; the supplied `dta1.xlsx` contains `Above 98.5%`, which does not match exact `Above 98.5`.
- Added real-workbook and exact-header regressions.
- Made the canonical audit field `conversion_events` consistently available on `AboveThresholdClassificationAudit` and its batch aggregation.
- Run bucket validation after in-memory auto-classification in the Streamlit validation helper.
- Verification: 190 pytest tests passed; Python compilation passed.

## 2026-11-23 — Above 98.5 conversion notification and audit trail
- Added the Streamlit section **Above 98.5 – Automatic Classification Summary** with dynamic detected, converted, populated-field, and not-eligible counts.
- Added a dynamic success notification and explicit before/after conversion rule.
- Added an expandable per-record audit table with source filename, original Excel row, trigger value, previous/updated classification values, and reason.
- Conversion events are created only for rows actually modified and are aggregated for batch/per-file reporting.
- Verification: 187 pytest tests passed; Python compilation passed.

## 2026-11-23 — Above 98.5 audit integration fix
- Fixed batch and per-file audit wiring for `Above 98.5` classification in `ConsolidationResult`.
- The Streamlit renderer now safely derives batch audit counts from per-file audits for cached or partially migrated results, and reports audit data as unavailable rather than inventing zero counts.
- Added matching, no-category, and Streamlit rendering regression coverage.
- Verification: 186 pytest tests passed; Python compilation passed.

## 2026-11-23 — Conditional Above 98.5 classification
- Added extra-source-column classification in `src/rca_consolidator/processing/above_threshold_classifier.py`.
- Matching uses the exact trimmed string `Above 98.5`; no extra-column name is hardcoded and numeric `98.7` is not equivalent.
- Classification runs after approved mappings and before standard filtering.
- Eligible rows receive `BSNL Media`, `Fluctuation`, and `Fluctuation` only when all three classification fields are blank.
- Rows are counted once across multiple extra columns. Added batch/per-file counts to `app.py`.
- Verification: 184 pytest tests passed; Python compilation passed.
- Limitation: no real-workbook or pixel-perfect reference verification was added.

## 2026-11-23 — Verified bucket reporting and formatted Excel export
- Implemented pairwise `Final Bucket` + `Bucket - 2` validation in `src/rca_consolidator/validation/bucket_validator.py`.
- Added per-file and batch bucket findings to `app.py`, including source filename and Excel row provenance.
- Added formatted `RCA_Data` workbook export in `src/rca_consolidator/export/excel_formatter.py` and `src/rca_consolidator/export/excel_writer.py`.
- Export behavior includes canonical 12-column validation, date formatting, text-preserved Site ID, numeric Outage Min., frozen header, Excel Table, borders, and banded fills.
- Bucket mismatches are not corrected and do not block consolidation in the current implementation.
- Verification: 175 pytest tests passed; Python compilation passed.
- Limitations: the actual bucket reference workbook was unavailable for mapping verification, and the November master workbook was unavailable for pixel-perfect visual comparison.
