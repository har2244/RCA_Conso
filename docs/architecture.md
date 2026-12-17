# Architecture Overview

The current implementation uses a `src`-based `rca_consolidator` package.
Root-level `app.py` owns the Streamlit interface and workflow orchestration;
it adds `src/` to `sys.path` before importing package modules.

Implemented core layers are ingestion, processing, validation, services, and
Excel export. `config/column_schema.py` provides the canonical schema and
mapping configuration. The `ui/`, `reporting/`, and `utils/` package
directories are placeholders; the active UI and report rendering have not
been moved into those packages.

For module responsibilities and workflow details, see
[technical_architecture.md](technical_architecture.md) and
[AI_PROJECT_CONTEXT.md](AI_PROJECT_CONTEXT.md).
