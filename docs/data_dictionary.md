# Data Dictionary

## Standardized `RCA_Data` output

The consolidation output contains the following required columns in this
order. Missing required columns fail schema validation; extra source columns
are used only where needed (including `Up Time Bucket` classification) and are
not included in the standardized output.

| Position | Column | Notes |
|---:|---|---|
| 1 | Date | Reporting calendar date; exported as an Excel date with `dd-mmm-yyyy` format. |
| 2 | Project | Canonical values: `LWE` or `4G Satu`; filename-scoped mixed-project rule applies. |
| 3 | Circle | Required authoritative source value; blanks are flagged, not filled or renamed. |
| 4 | Site ID | Preserved as a text identifier where available. |
| 5 | Site Name | Source site name. |
| 6 | OA | Source operational area value. |
| 7 | BA | Source business area value. |
| 8 | O&M Start (Yes/No) | Eligible rows must have trimmed, case-insensitive `Yes`. |
| 9 | Outage Min. | Eligible rows must have a numeric value greater than zero. |
| 10 | Final Bucket | Pair-validated with `Bucket - 2`; mismatch findings are informational. |
| 11 | Bucket - 2 | Pair-validated with `Final Bucket`; original value is preserved. |
| 12 | RCA | Root-cause description; may be set by the conditional classification rule. |

Empty, whitespace-only, and null mandatory cells are normalized and reported
by row and column during cleaning/validation. Native dates and unambiguous ISO
date values are standardized; ambiguous or unsupported values are preserved
and reported. Text Site IDs retain leading zeros. A numeric Site ID whose
leading zeros exist only in an unsupported Excel number format may not be
recoverable by the reader; supported zero-padding formats are handled by the
current ingestion code.

`Circle` is mandatory and authoritative: a missing column fails schema
validation, blank values are flagged, original values are preserved, and no
single-circle-per-workbook assumption is made.
