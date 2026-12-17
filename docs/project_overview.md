# Project Overview

RCA Consolidation System is a Streamlit application for validating and
consolidating daily telecom Root Cause Analysis workbooks received from
multiple circles. It reads only `RCA_Data`, maps the fixed 12-column schema,
validates Project identity, reports bucket findings, reviews full-dataset
exact duplicates, filters eligible records for the selected reporting date,
and offers a formatted Excel download.

Project values are canonicalized as `LWE` and `4G Satu`. Recognized 4G
Saturation variants normalize in memory; mixed canonical values are permitted
only when the trimmed workbook basename begins with `RCA_Consolidation_`.
Conditional `Above 98.5` classification uses the exact source column
`Up Time Bucket` and does not overwrite existing classifications.

Duplicate review happens before the selected-date filter and keys on all 12
standardized columns, including Date. Users explicitly choose to remove later
occurrences or keep all occurrences; Reset clears that decision. Uploaded
workbooks are never modified.

`CircleFocused` / `RCA Summary` sheets and standalone validation-report
workbook sheets are not implemented. The bucket mapping and export styling
still need independent comparison with their reference workbooks.
