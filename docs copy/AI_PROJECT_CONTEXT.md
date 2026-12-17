# AI Project Context — Legacy Mirror

The canonical, current handoff is
[`../docs/AI_PROJECT_CONTEXT.md`](../docs/AI_PROJECT_CONTEXT.md). Start a new
assistant session with [`../AI_START_HERE.md`](../AI_START_HERE.md).

Current verified baseline (2026-11-26): **234 pytest tests passed** and
**73 Python files compiled** across `app.py`, `src`, `config`, `scripts`, and
`tests`.

The implemented Streamlit app reads `RCA_Data`, validates schema and Projects,
classifies qualifying `Above 98.5` rows, reports non-blocking bucket findings,
reviews exact duplicates across all eligible dates, filters final output by
the selected reporting date, and exports a formatted workbook. Project
identifiers are `LWE` and `4G Satu`; mixed values are allowed only for a
trimmed `RCA_Consolidation_` basename. Duplicate equality uses all 12
standardized columns including Date; the UI has Remove, Keep, and Reset
decisions.

Use local Anaconda Python through `START_APP.bat` from `C:\Conso`; no project
`.venv` exists. Restart after changing `src/` modules to refresh Streamlit's
imports. Summary sheets and standalone validation-report workbook sheets are
not implemented. See the canonical context for architecture and open items.
