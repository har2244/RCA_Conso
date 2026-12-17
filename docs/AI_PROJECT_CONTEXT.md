# AI Project Context

This is the canonical detailed handoff for assistants working in `C:\Conso`.
Start with [../AI_START_HERE.md](../AI_START_HERE.md) for a brief overview,
verified baseline, and next-session workflow.

## Purpose and current state

The RCA Consolidation System is a working Streamlit application for validating
and consolidating telecom Root Cause Analysis Excel workbooks. It processes
uploaded workbooks in memory and never rewrites the uploaded source files.
On 2026-11-26, the full suite had **234 passing tests** and Python compilation
passed for **73 files** under `app.py`, `src`, `config`, `scripts`, and `tests`.

## Runtime and launcher

- Workspace root: `C:\Conso`.
- Use the local Anaconda Python installation; this workspace has no project
  `.venv`.
- Run `START_APP.bat` from the workspace. It executes
  `python -m streamlit run app.py --server.address localhost --server.port
  8501`.
- Open `http://localhost:8501`.
- `app.py` places `C:\Conso\src` first on `sys.path`.
- Restart the Streamlit process after changing backend modules under `src/` so
  it does not continue serving cached imports.

## Implemented workflow

1. Prepare uploaded workbooks, read only `RCA_Data`, detect/review headers,
   validate the required schema, and obtain approval for fuzzy mappings.
2. Validate Project values and report normalization and assignment.
3. Classify rows from `Up Time Bucket` when the trimmed, case-insensitive
   value is `Above 98.5` or `Above 98.5%`. Set `Final Bucket = BSNL Media`,
   `Bucket - 2 = Fluctuation`, and `RCA = Fluctuation` only when all three
   fields are blank. Show summary and per-row audit details.
4. Validate `Final Bucket` and `Bucket - 2` pairwise. Keep original values;
   findings are informational and non-blocking. The issues table groups
   multiple reasons and displays `Source filename`, `Excel row number`, Date,
   Site ID, Site Name, the remaining standardized fields, and `Error reason`.
   Dates are formatted `YYYY-MM-DD`; missing cells display as `—`.
5. Review exact duplicates across the full eligible batch after `O&M Start =
   Yes` and numeric `Outage Min. > 0` filtering, before reporting-date
   filtering. The exact key is all 12 standardized columns, including Date.
6. Require a batch duplicate decision (remove later rows or keep all rows)
   when groups exist. Each group shows its ID, Role, Occurrence, source
   filename, original Excel row number, and all 12 standardized columns.
   `Reset Duplicate Decision` clears an active choice and restores the
   decision gate, including after consolidation. Upload, header-row, and
   Project-decision changes reset the choice; changing reporting date does not.
7. Filter output to the selected reporting date and export the canonical
   `RCA_Data` worksheet. Audit metrics keep full-dataset duplicate counts
   separate from final selected-date record counts.

Service/standalone callers without interactive duplicate decisions preserve
the default keep-first/remove-later behavior.

## Project identity rules

- Canonical projects: `LWE` and `4G Satu`.
- Recognized case/spacing/hyphen forms of `4G Satu` / `4G Saturation`
  normalize in memory and are reported.
- A blank Project cell may be assigned `4G Satu` only when its `Circle`
  identifies a recognized 4G Satu/Saturation variant. Nonblank Project values
  are not overwritten.
- A workbook may contain both canonical Projects only if its trimmed basename
  starts with `RCA_Consolidation_`, case-insensitively.
- The Streamlit validation report explains when this filename-scoped
  mixed-Project allowance is used.
- Unsupported values and unresolved blank Project values remain invalid.
- The `Circle` column is required and authoritative. Blank Circle values are
  flagged; existing Circle values are preserved and not automatically renamed.

## Standard output columns

The canonical order is `Date`, `Project`, `Circle`, `Site ID`, `Site Name`,
`OA`, `BA`, `O&M Start (Yes/No)`, `Outage Min.`, `Final Bucket`,
`Bucket - 2`, `RCA`.

## Architecture and file map

- `app.py` — Streamlit UI and workflow orchestration; inserts `src/` into
  `sys.path`.
- `START_APP.bat` — workspace launcher on port 8501.
- `config/column_schema.py` — canonical column schema and mapping setup.
- `src/rca_consolidator/ingestion/` — workbook/sheet reading and header
  detection.
- `src/rca_consolidator/processing/` — mapping, cleaning, conditional
  classification, filters, duplicate handling, and consolidation.
- `src/rca_consolidator/validation/` — schema, Project, data, and bucket
  validation.
- `src/rca_consolidator/services/consolidation_service.py` — prepared-file
  classification, duplicate preview, consolidation orchestration, and audits.
- `src/rca_consolidator/export/` — workbook writing and formatting.
- `scripts/run_real_workbook_test.py` — standalone runner requiring a
  reporting date.
- `tests/` — AppTest, unit, service, and export coverage.
- `src/rca_consolidator/ui/`, `reporting/`, and `utils/` currently contain
  placeholders; active UI/report presentation lives in `app.py`.

## Export behavior

The download contains one `RCA_Data` worksheet with the 12 columns in order,
`dd-mmm-yyyy` dates, text-preserved Site ID, numeric Outage Min., a frozen
header, a filterable Excel Table, Calibri 8pt, royal-blue (`#4472C4`) header,
cell borders, and no striped rows. Formatting is applied to an export copy.

## Open items

- Circle-wise / `RCA Summary` workbook sheets and standalone validation-report
  workbook sheets are not implemented.
- The bucket map in `bucket_validator.py` has not been independently checked
  against `Final Buckets & Sub Bucket bucketization.xlsx`, which is not
  available in this workspace.
- Export appearance has not been pixel-compared with the November master
  workbook, which is not available here.
- Whether bucket findings should ever block consolidation or require an
  approval step remains a future business decision; current behavior is
  informational/non-blocking.

## Working with this project

Inspect live source and tests before making assumptions. Preserve the existing
behavior and architecture; make only requested, surgical changes. Explain each
terminal command before running it, including its purpose, affected files or
processes, and risks. Ask before stopping a running server. Never modify
uploaded workbooks; operate on in-memory data. Update directly related docs
and report exact test and compilation results.
