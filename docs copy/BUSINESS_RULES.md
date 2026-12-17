# Business Rules — Legacy Mirror

The canonical, current business rules are maintained in
[`../docs/business_rules.md`](../docs/business_rules.md). This mirror is
updated to prevent old handoff copies from presenting conflicting behavior.

- Read only `RCA_Data`; retain the 12 canonical columns in the documented order.
  Keep uploaded workbooks unchanged and operate on in-memory data.
- Canonical Projects are `LWE` and `4G Satu`. Normalize recognized
  `4G Satu`/`4G Saturation` forms; fill blank Project only when authoritative
  Circle identifies `4G Satu`. Mixed canonical values are allowed only for a
  trimmed basename starting with `RCA_Consolidation_` (case-insensitive).
- Classify from exact source column `Up Time Bucket` only for trimmed,
  case-insensitive `Above 98.5` or `Above 98.5%`, and only if all three
  classification fields are blank.
- Bucket mismatches are informational and non-blocking; values are not
  corrected. Findings include source provenance and all standardized columns.
- Review duplicates across all eligible dates after O&M Yes and positive
  outage filtering, before selected-date filtering. All 12 columns, including
  Date, define equality. The UI provides batch Remove, Keep, and Reset.
- Export the selected reporting date to a formatted `RCA_Data` worksheet.
  Summary sheets and standalone validation-report sheets are not implemented.

The bucket mapping and export appearance still require independent comparison
with their reference workbooks, which are unavailable in this workspace.
