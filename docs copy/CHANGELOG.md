# Changelog — Legacy Mirror

The canonical changelog is [`../docs/CHANGELOG.md`](../docs/CHANGELOG.md).
Current verified state (2026-11-26): **234 pytest tests passed** and
**73 Python files compiled**. Duplicate review now covers all eligible dates
before reporting-date filtering, and exported table striping is disabled.

Entries below are historical records of behavior at the time and are
superseded where they differ from the current rules. In particular, older
notes about selected-date duplicate scope or banded export rows are not the
current behavior.

## 2026-11-23 — classify_prepared_file startup import verification
- Verified the helper exists in the service module and imports directly; no circular import or outdated import path was found in the current source.
- Restarted Streamlit using system Python; HTTP 200 confirmed startup.
- Added explicit import coverage. Full suite: 195 passed; compilation passed.
- No project `.venv` was present.

## 2026-11-23 — Classifier signature and shared validation result
- Verified the canonical classifier signature with source filename and header-row metadata.
- Validation and consolidation now reuse one per-file classification result.
- Added validation-report and no-duplicate-conversion regressions.
- Verification: 194 pytest tests passed; compilation passed.

## 2026-11-23 — Above 98.5 percentage-suffix support
- Updated exact `Up Time Bucket` matching to accept `Above 98.5` or `Above 98.5%`, after trimming and case-folding.
- Added real `dta1.xlsx` detection and 12-column cleanup regressions.
- Verification: 193 pytest tests passed.

## 2026-11-23 — Real-workbook detection repair
- Detection now scans exact `Up Time Bucket` only.
- Stage tracing of `dta1.xlsx` confirmed the header/value survive ingestion and mapping, but source values are `Above 98.5%`, which is not a match under the exact rule.
- The `conversion_events` audit field is canonical across per-file and batch audits.
- Verification: 190 pytest tests passed.

## 2026-11-23 — Above 98.5 conversion notification and audit trail
- Added the dedicated Streamlit automatic-classification summary and dynamic conversion counts.
- Added explicit conversion explanation and an expandable detailed conversion audit.
- Audit events are emitted only for actually modified records and preserve source row attribution.
- Verification: 187 pytest tests passed.

## 2026-11-23 — Above 98.5 audit integration fix
- Fixed the `ConsolidationResult.above_threshold_audit` integration and Streamlit access.
- Batch audits can be derived from per-file audits for stale cached results; missing audit data is shown as unavailable, not zero.
- Added matching, no-category, and Streamlit rendering regressions.
- Verification: 186 pytest tests passed; Python compilation passed.

## 2026-11-23 — Conditional Above 98.5 classification
- Added `src/rca_consolidator/processing/above_threshold_classifier.py`.
- The processor scans extra source columns only, trims string values for exact `Above 98.5` matching, and counts a row once when multiple extra columns contain the category.
- Rows qualify only when `Final Bucket`, `Bucket - 2`, and `RCA` are all blank.
- Eligible rows are assigned `BSNL Media`, `Fluctuation`, and `Fluctuation`.
- Integrated classification after approved mappings and before filtering in `src/rca_consolidator/services/consolidation_service.py`.
- Added batch and per-file counts to `app.py`: records containing the category, eligible, successfully classified, not classified due to populated fields, and not eligible.
- Added focused processor, multi-workbook, immutability, and Streamlit report tests.
- Verification: 184 pytest tests passed; Python compilation passed.
- Limitation: extra-column header names are not guessed or hardcoded; matching is exact after trimming outer whitespace.

## 2026-11-23 — Verified bucket reporting and formatted Excel export
- Implemented pairwise `Final Bucket` + `Bucket - 2` validation in `src/rca_consolidator/validation/bucket_validator.py`.
- Added Streamlit per-file and batch bucket findings in `app.py`, including source filename and Excel row provenance.
- Added formatted `RCA_Data` workbook export in `src/rca_consolidator/export/excel_formatter.py` and `src/rca_consolidator/export/excel_writer.py`.
- Export behavior includes schema-order validation, date formatting, text-preserved Site ID, numeric Outage Min., frozen header, table autofilter, borders, and banded fills.
- Bucket mismatches remain informational and do not silently correct values or block consolidation in the current implementation.
- Files involved: `app.py`, `src/rca_consolidator/validation/bucket_validator.py`, `src/rca_consolidator/export/excel_formatter.py`, `src/rca_consolidator/export/excel_writer.py`, `tests/test_app.py`, `tests/test_validation/test_bucket_validator.py`, `tests/test_export/test_excel_writer.py`.
- Verification: full pytest result was 175 passed; Python compilation completed successfully.
- Limitations: the pairwise mapping was not re-opened against the actual reference workbook, and formatting was not manually compared pixel-for-pixel with the November master workbook.

## 2026-11-23 — Cross-tool AI handoff documentation
- Added portable project context, business rules, architecture, decisions, status, and handoff instructions.
- Recorded bucket mapping as provisional pending source-workbook verification.
- Recorded bucket validation and Excel formatting as pending, not implemented.

## 2026-11-20 — Latest reported implementation (from user-provided Copilot report)
- Added Circle-based automatic Project assignment for missing Project cells when Circle contains recognized 4G Satu / 4G Saturation variants.
- Existing nonblank Project values preserved.
- Unrelated or blank Circle values remain on manual-resolution path.
- Reported verification: 167 tests passed; Python compilation passed.

## Earlier milestones (exact dates/commits not independently verified)
- Header detection within first five rows.
- Project identity validation and approval workflow.
- Reporting-date selection.
- Date, O&M Start = Yes, and Outage Min. > 0 filters.
- Per-file and batch filter reporting.
- Consolidation and exact duplicate removal.

## Update convention
Add newest entry at top. Include date, user-visible behaviour, files changed, tests and exact result, manual verification, and known limitations.
