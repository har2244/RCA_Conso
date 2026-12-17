# RCA AI Handoff

For a new AI assistant, share [AI_START_HERE.md](AI_START_HERE.md) first.
It is the primary handoff and points to the canonical project context at
[docs/AI_PROJECT_CONTEXT.md](docs/AI_PROJECT_CONTEXT.md).

This workspace is at `C:\Conso`. The latest verified baseline is
**2026-11-26**: **234 pytest tests passed** and Python compilation passed for
**73 files** across `app.py`, `src`, `config`, `scripts`, and `tests`.

Run the app with `START_APP.bat` using local Anaconda Python; no project
`.venv` exists. The local URL is `http://localhost:8501`. `app.py` prepends
`C:\Conso\src` to `sys.path`. Restart Streamlit after changes to backend
modules under `src/` to load fresh module code.

Current behavior includes Project normalization and filename-scoped mixed
Project validation, conditional `Above 98.5` classification, full-row bucket
findings, full-dataset exact duplicate review with Remove/Keep/Reset
decisions, and formatted Excel export. The 12-column schema and open items
are documented in `docs/AI_PROJECT_CONTEXT.md` and `docs/business_rules.md`.
Circle/overall summary sheets and standalone validation-report sheets are not
implemented. Bucket mapping and export styling still need comparison with
their unavailable reference workbooks.
