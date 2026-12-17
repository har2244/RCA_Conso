# Start Here — RCA Consolidation System

You are joining an existing Python project: RCA Data Consolidation System.

## First, before changing code
1. Read `README.md` (if present), `docs/AI_PROJECT_CONTEXT.md`, `docs/BUSINESS_RULES.md`, `docs/TECHNICAL_ARCHITECTURE.md`, `docs/PROJECT_STATUS.md`, `docs/CHANGELOG.md`, and `docs/DECISIONS.md`.
2. Inspect the actual repository tree and relevant source files. Documentation may lag behind code.
3. Inspect or run existing tests.
4. Summarize your understanding and identify discrepancies before editing.
5. Work one milestone at a time. Do not rewrite the application.

## User preferences
- Explain technical concepts in simple, practical language; the user is learning.
- User may switch between GitHub Copilot, Antigravity, or another AI coding tool.
- Act as a project architect/reviewer and provide focused implementation prompts when asked.
- Do not modify code unless the user explicitly asks for implementation.
- Ask when a business rule is ambiguous; do not invent rules.
- Preserve working features; avoid unrelated refactoring.
- Never silently change source data or business values.
- Explain terminal commands, their purpose, affected files, and risks before asking the user to approve them.
- Never ask the user to approve commands blindly.

## Implementation discipline
- Never modify uploaded source workbooks; work on in-memory copies.
- Fuzzy header suggestions and ambiguous corrections require explicit approval.
- Keep UI, ingestion, validation, processing, reporting, and export concerns separate.
- Add tests for every business-rule change.
- Run full pytest and compilation after changes.
- Report files changed, tests run/results, manual test steps, and unresolved issues.
- Update `docs/PROJECT_STATUS.md` and `docs/CHANGELOG.md` after every completed milestone.

## Current verified status

Last verified on **2026-11-26**: **242 pytest tests passed** and Python
compilation passed for **77 Python files** across `app.py`, `src`, `config`,
`scripts`, and `tests`.

The workspace has no project `.venv`; `START_APP.bat` terminates any stale
listener on port 8501, uses the local Anaconda/PATH Python, and starts
Streamlit on port 8501. `app.py` prepends `C:\Conso\src` to `sys.path`.
Restart the launcher after changing `src/` modules to avoid stale Streamlit
imports. `START_RCA_APP.bat` is not present.

Implemented behavior includes conditional `Above 98.5` classification from
exact source column `Up Time Bucket`, informational bucket validation with
full row context, filename-scoped mixed Project validation, all-date
duplicate review with batch Remove/Keep/Reset decisions, dynamic Master Site /
Project Reference workbook upload, and Date & Circle Coverage Summary
(including optional `Coverage_Summary` Excel export). Details and open
items are in `docs/AI_PROJECT_CONTEXT.md`.

The bucket reference workbook and November master workbook are not available
in the workspace, so the coded bucket mapping and pixel-perfect export
appearance have not been independently verified against them.

## Current architecture and open roadmap

`app.py` owns Streamlit UI/workflow orchestration. Implemented package layers
are under `src/rca_consolidator/ingestion/`, `processing/`, `validation/`,
`services/`, and `export/`; `config/column_schema.py` provides the canonical
schema. Package `ui/`, `reporting/`, and `utils/` directories are placeholders.
The standalone service runner is `scripts/run_real_workbook_test.py`.

Open roadmap items: implement CircleFocused/RCA Summary sheets and standalone
validation-report workbook sheets; independently verify the bucket mapping
against its reference workbook; compare export styling against the November
master workbook; and decide whether bucket mismatches should remain
informational or ever require approval/blocking.

## How to start the next session

Read this file first, then `docs/AI_PROJECT_CONTEXT.md`, `docs/business_rules.md`,
`docs/technical_architecture.md`, `docs/PROJECT_STATUS.md`,
`docs/DECISIONS.md`, and `docs/CHANGELOG.md`. Inspect relevant live code/tests
before editing. Explain the purpose, affected files/processes, and risks of
terminal commands before running them; ask before stopping an existing server.

## Expected completion report
- What changed
- Business behaviour
- Files changed
- Tests added/run and exact result
- Manual verification steps
- Known limitations
- Documentation updated
