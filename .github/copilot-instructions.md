# Copilot Instructions

## Project context

RCA Consolidation System is an implemented Streamlit workflow for telecom
Root Cause Analysis (RCA) workbooks. It reads `RCA_Data`, validates the
12-column schema and Project identity, reviews bucket findings and exact
duplicates, filters output to a selected reporting date, and exports a
formatted workbook. Circle/overall summary sheets and standalone validation
report workbook sheets are not implemented.

The `Circle` column in `RCA_Data` is the authoritative Circle source. It is
mandatory; a missing column fails schema validation. Do not require manual
Circle selection during normal uploads or overwrite worksheet values with a
selected Circle. Flag blank Circle values in validation results without
silently filling them. Preserve original Circle values during consolidation;
do not automatically rename or correct them. Do not assume a workbook contains
only one Circle unless a separate business rule establishes that.

Canonical Projects are `LWE` and `4G Satu`. Recognized `4G Satu` /
`4G Saturation` variants normalize in memory. Blank Project cells are filled
with `4G Satu` only when Circle identifies that project. A mixed canonical
Project workbook is allowed only if its trimmed basename starts with
`RCA_Consolidation_` (case-insensitive); unsupported and unresolved values
remain invalid.

Exact duplicate review runs across all dates after O&M Start = Yes and
positive Outage Min. filtering, before reporting-date filtering, using all
12 columns including Date. The UI provides batch Remove, Keep, and Reset
decisions. `Above 98.5` classification and non-blocking bucket validation are
also implemented.

## Architecture principles

- Keep the `src`-based `rca_consolidator` package.
- Keep ingestion, processing, validation, services, and export concerns
  separated. Root `app.py` currently owns Streamlit UI and report rendering;
  package `ui/`, `reporting/`, and `utils/` are placeholders.
- Keep core business rules independently testable and UI-independent.
- Keep configuration centralized; avoid coupling business rules to Streamlit
  or Excel file-format details.
- Prefer cohesive modules with a single responsibility and avoid unnecessary
  classes or abstractions.

## Coding standards

- Use clear, idiomatic, type-annotated Python for implementation.
- Follow existing conventions and add focused pytest coverage for new behavior.
- Reuse existing dependencies and helpers; do not add dependencies without need.
- Surface invalid inputs and operational errors explicitly.
- Keep documentation aligned with architecture and implemented behavior.

## Scope control

- Implement only functionality explicitly requested by the user.
- Implement only explicitly requested behavior; do not add speculative
  abstractions or unrelated features.
- Never modify uploaded source workbooks; operate on in-memory copies.
- Inspect relevant source, tests, and docs before editing; preserve useful
  existing work.
- Explain terminal commands in simple language before running them, including
  purpose, affected files/processes, and risks. Ask before stopping a server.
- Current verified baseline: 234 pytest tests passed and 73 Python files
  compiled on 2026-11-26.
