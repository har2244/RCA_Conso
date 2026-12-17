# Project Status — Legacy Mirror

The canonical status is maintained in [`../docs/PROJECT_STATUS.md`](../docs/PROJECT_STATUS.md).
This mirror reflects the verified state as of **2026-11-26**.

## Verified implementation and baseline

- The Streamlit workflow reads only `RCA_Data`, reviews headers/mappings,
  validates schema and Projects, classifies eligible `Above 98.5` rows,
  reports bucket findings, reviews full-dataset duplicates, filters to the
  selected reporting date, and exports a formatted workbook.
- Canonical Projects are `LWE` and `4G Satu`; recognized 4G variants normalize
  in memory. Mixed canonical values are permitted only when the trimmed
  basename starts with `RCA_Consolidation_` (case-insensitive).
- Bucket findings display source/row provenance and all 12 standardized
  values. They are informational and non-blocking.
- Duplicate review runs after O&M Yes and positive Outage Min. filtering and
  before reporting-date filtering, using all 12 columns including Date. The
  UI provides Remove, Keep, and Reset decisions.
- Export has the canonical 12-column order, `dd-mmm-yyyy` dates, text Site ID,
  numeric Outage Min., frozen header, filterable table, Calibri 8pt, blue
  header, borders, and no striped rows.
- Full pytest: **234 passed**. Compilation: **73 Python files passed** across
  `app.py`, `src`, `config`, `scripts`, and `tests`.
- Runtime: local Anaconda Python, no project `.venv`; launch with
  `START_APP.bat` at `http://localhost:8501`. Restart after backend changes
  under `src/`.

## Open items

- The bucket map has not been independently checked against the unavailable
  `Final Buckets & Sub Bucket bucketization.xlsx` reference.
- Export styling has not been pixel-compared with the unavailable November
  master workbook.
- CircleFocused/RCA Summary sheets and standalone validation-report workbook
  sheets are not implemented.
- Whether bucket findings should ever block or require approval is undecided;
  current behavior remains informational/non-blocking.
