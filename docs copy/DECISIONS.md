# Decisions and Open Questions — Legacy Mirror

The canonical decisions register is
[`../docs/DECISIONS.md`](../docs/DECISIONS.md). Current settled behavior:

- Process only `RCA_Data` and output the canonical 12-column schema.
- Canonical Projects are `LWE` and `4G Satu`; normalized mixed values are
  allowed only for a trimmed `RCA_Consolidation_` basename.
- Conditional classification checks exact source header `Up Time Bucket`;
  bucket findings do not auto-correct values and are informational.
- Exact duplicate groups span all eligible dates and use all 12 columns,
  including Date. The UI requires Remove or Keep, with Reset to clear a choice.
- Export is a formatted single `RCA_Data` worksheet with table striping
  disabled.

Open: whether bucket findings should ever block or require approval.
The bucket mapping and pixel-perfect export appearance still require review
against reference workbooks that are unavailable in this workspace.
