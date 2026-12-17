# Business Rules

This document records implemented behavior and explicitly unresolved rules.

- Accept multiple Excel workbooks and use only the `RCA_Data` worksheet.
- Retain the 12 mandatory standardized columns and reject missing mandatory columns.
- Present potential spelling/mapping corrections for approval before applying them.
- Use `LWE` and `4G Satu` as the canonical Project values. Automatically normalize
  trimmed, case-insensitive spacing/hyphen variants of `4G Satu` and
  `4G Saturation` in memory without approval, and report each changed value with
  its source filename and data/Excel row positions.
- When Project is missing or blank, assign `4G Satu` only to rows whose
  authoritative Circle value identifies the 4G Satu/Saturation project. Preserve
  existing Project values, including `LWE`; unrelated or blank Circle values
  still require the existing manual resolution.
- After in-memory 4G normalization and Circle-based assignment, allow both
  canonical Project values (`4G Satu` and `LWE`) in one workbook only when its
  trimmed basename starts with `RCA_Consolidation_`, case-insensitively. Unknown
  or unresolved missing values remain invalid. Every other workbook retains
  the strict single-project rule.
- Use the `Circle` column in `RCA_Data` as the authoritative Circle source.
- Detect exact duplicates across the full uploaded batch after O&M Start = Yes
  and positive Outage Min. filtering, but before selecting the reporting date.
  Use all 12 standardized columns (including Date and Circle) as the exact
  duplicate key; identical sites on different dates are not duplicates.
- As soon as schema and Project validation pass, show every full-dataset
  duplicate group with its first occurrence and subsequent rows, source
  filename, original Excel row, and all standardized values. Require one
  explicit batch decision: remove later duplicates from every group or keep
  every occurrence. The approval controls are `Approve & Remove All
  Duplicates` and `Keep All Duplicates`; show `Reset Duplicate Decision` after
  a choice so the user can clear it and re-approve.
- A full-dataset duplicate decision remains active when the reporting date
  changes. Resetting it blocks consolidation again while duplicate groups
  exist. The selected reporting date still determines which rows appear in the
  final consolidated output.
- Removing a group keeps its first occurrence and removes only later rows.
  Keeping a group retains every occurrence. Report full-dataset duplicate
  rows detected, removed, and kept separately from final selected-date record
  counts.
- Service and standalone CLI callers that provide no interactive decisions
  retain the existing default behavior: keep the first occurrence and remove
  subsequent exact matches.
- Validate `Final Bucket` plus `Bucket - 2` as a pair and report mismatches without changing source workbooks.
- In the Streamlit workflow, **Consolidation Reporting Date** selection happens immediately after Schema and Project validation pass (before Bucket Validation and Duplicate Review). Until a reporting date is chosen, Bucket Validation is deferred.
- Once a reporting date is selected, Bucket Validation and Exact Duplicate Review in the Streamlit UI are scoped to qualifying records matching that selected reporting date (`Date == reporting_date`, `O&M Start = Yes`, `Outage Min. > 0`), while manual overrides remain stored in `st.session_state` by `(source_filename, excel_row_number)`.
- Bucket Validation findings remain informational and non-blocking, with optional interactive in-memory editing (`Select` checkboxes, inline editing, bulk assignment, `Clear All Filters`, `Hide / Show Resolved Rows`, multi-step `Undo`, and `Reset Manual Bucket Edits`) applied to consolidated output when edited. Show the source filename, Excel row, all 12 standardized values from the affected classified row, and combined reasons when that row has multiple findings. Keep Date, Site ID, and Site Name near the front of the table; render Date as `YYYY-MM-DD` and missing cells as `—`.
- Filter by the selected reporting date, O&M Start = Yes, and Outage Min. > 0.
- Export a formatted `RCA_Data` worksheet with canonical headers on Row 1 and
  records from Row 2, a frozen header, royal-blue header styling, white data
  rows, and light-gray cell borders. Do not insert a summary/totals row above
  the header. Circle summary sheets and standalone validation workbook sheets
  are not implemented.

## Circle source-of-truth

- The mandatory `Circle` column in `RCA_Data` is authoritative. If it is
  missing, the workbook fails schema validation.
- Do not require manual Circle selection during normal uploads, or use a
  manually selected Circle to overwrite or replace values from the worksheet.
- Flag blank Circle values in validation results; do not silently fill them.
- Preserve original Circle values during consolidation. Do not automatically
  rename or correct them.
- Do not assume an uploaded workbook contains only one Circle unless a
  separate business rule explicitly establishes that.

The pairwise bucket mapping remains provisional until the actual reference workbook is independently reopened and verified.

## Conditional Above 98.5 classification
- Scan the exact source column `Up Time Bucket`.
- Match `Above 98.5` or `Above 98.5%` after trimming and case-folding.
- Count a row once even if multiple extra columns contain the category.
- Require `Final Bucket`, `Bucket - 2`, and `RCA` to all be blank.
- Assign `BSNL Media`, `Fluctuation`, and `Fluctuation`; never overwrite populated fields.
- Run before date/O&M/outage filtering and remove extras from final standardized output.
- Display a dedicated automatic-classification summary after consolidation.
- Show dynamic detected, converted, populated-field-blocked, and not-eligible counts.
- Record a detailed audit event only for a row that is actually modified.
- Audit events retain source filename, original Excel row, trigger value, previous values, updated values, and reason even when filtering or deduplication occurs later.
- Accept trimmed, case-insensitive `Above 98.5` or `Above 98.5%`.
- Do not match numeric values or other categories such as `Below 98.5%` or `98.5-98.5%`.

## Dynamic Master Reference & Coverage Summary
- Never hardcode Circle lists or `O&M Start = Yes` site counts. Derive active `(Project, Circle)` pairs and site counts dynamically from an uploaded Master Site / Project Reference workbook (`Sheet1` or first worksheet).
- Dynamically locate `Project`, `Circle`, optional site ID (`btsIpId` or `Site ID`), and any header starting with `O&M Start` (case-insensitive after trimming).
- Normalize `Project` (`4G Satu.` / `4G Saturation` variants -> `4G Satu`; `LWE` -> `LWE`), normalize `Circle` (trimmed uppercase, mapping full circle names/aliases such as `ODISHA`/`ORISSA` -> `OD`, `MADHYA PRADESH` -> `MP`, `RAJASTHAN` -> `RJ`, `JHARKHAND` -> `JH`, `CHHATTISGARH` -> `CG`, `BIHAR` -> `BH`, `TELANGANA` -> `TL`, `WEST BENGAL` -> `WB`, `UTTAR PRADESH` -> `UP`, `MAHARASHTRA` -> `MH`, `ANDHRA PRADESH` -> `AP` on both the master baseline and RCA dataset), and filter active sites where the `O&M Start*` column equals `Yes` (trimmed, case-insensitive).
- Evaluate coverage across `[start_date, end_date]` separately per `(Project, Circle)` pair so overlapping circles (e.g., `MP`, `OD`) are tracked independently for `4G Satu` and `LWE`.
- When a Master Reference Workbook with a `Site ID` (`btsIpId` / `Site ID`) and `O&M Start*` column is uploaded, cross-verify every RCA row's normalized `Site ID` and `O&M Start (Yes/No)` against the master lookup (`Matched Yes`, `Matched No`, `Mismatch — Master is Yes, Uploaded is No/Blank`, `Mismatch — Master is No, Uploaded is Yes`, `Site ID Not Found in Master Sheet`). Never silently overwrite `O&M Start (Yes/No)`; apply master values only in memory upon explicit user approval (`Apply Master O&M Start Values to Mismatched Rows (In-Memory)`), with `Reset O&M Start Overrides`.
- When coverage summary results exist, export a second worksheet `Coverage_Summary` alongside the unchanged 12-column `RCA_Data` sheet.
