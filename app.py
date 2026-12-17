"""Streamlit workbook configuration, validation, and consolidation UI."""

import hashlib
import json
import sys
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

try:
    from st_aggrid import (
        AgGrid,
        DataReturnMode,
        GridOptionsBuilder,
        GridUpdateMode,
        JsCode,
    )

    _HAS_AGGRID = True
except ImportError:
    _HAS_AGGRID = False

from config.column_schema import MANDATORY_COLUMNS

PROJECT_ROOT = Path(__file__).resolve().parent
SOURCE_ROOT = PROJECT_ROOT / "src"
source_root = str(SOURCE_ROOT)
while source_root in sys.path:
    sys.path.remove(source_root)
sys.path.insert(0, source_root)

from rca_consolidator.services.consolidation_service import (
    ConsolidationResult,
    DuplicateReviewGroup,
    FileProcessingStatus,
    PreparedBatchResult,
    PreparedFile,
    classify_prepared_file,
    consolidate_prepared_files,
    extract_coverage_dataset,
    prepare_files,
    preview_duplicate_review,
)
from rca_consolidator.ingestion.excel_reader import ExcelReadError
from rca_consolidator.ingestion.master_reference_reader import (
    MasterReferenceBaseline,
    MasterReferenceError,
    read_master_reference,
)
from rca_consolidator.reporting.coverage_summary import (
    CoverageSummaryResult,
    _parse_calendar_date,
    build_coverage_summary,
    get_valid_date_bounds,
)
from rca_consolidator.processing.above_threshold_classifier import (
    aggregate_above_threshold_audits,
)
from rca_consolidator.processing.data_cleaner import is_blank_value
from rca_consolidator.processing.record_filter import filter_rca_records
from rca_consolidator.export.workbook_patcher import patch_uploaded_workbook_bytes
from rca_consolidator.export.excel_writer import write_rca_workbook
from rca_consolidator.validation.project_validator import (
    APPROVED_PROJECT_VALUES,
    ProjectIdentityResult,
    ProjectIdentityStatus,
    apply_circle_project_assignment,
    apply_project_assignment,
    apply_project_value_corrections,
    normalize_project_values,
    suggest_project_value_corrections,
    validate_project_identity,
)
from rca_consolidator.validation.bucket_validator import (
    BucketValidationResult,
    apply_bucket_overrides,
    evaluate_bucket_pair,
    get_all_sub_bucket_options,
    get_allowed_bucket_options,
    validate_bucket_combinations,
)
from rca_consolidator.validation.om_start_verifier import (
    OM_START_COLUMN,
    STATUS_MISMATCH_MASTER_NO,
    STATUS_MISMATCH_MASTER_YES,
    STATUS_NOT_IN_MASTER,
    OmStartFileVerificationResult,
    OmStartFinding,
    apply_om_start_overrides,
    normalize_om_start,
    normalize_site_id,
    verify_om_start_against_master,
)
from rca_consolidator.validation.schema_validator import (
    SchemaStatus,
    validate_dataframe_schema,
)


def _upload_signature(uploaded_files: list[Any]) -> tuple[tuple[str, str], ...]:
    """Identify the exact upload set without changing its stream positions."""
    return tuple(
        (
            uploaded_file.name,
            hashlib.sha256(uploaded_file.getvalue()).hexdigest(),
        )
        for uploaded_file in uploaded_files
    )


def _prepare_uploaded_files(
    uploaded_files: list[Any],
    manual_header_rows: dict[str, int],
    upload_key: str,
) -> PreparedBatchResult:
    prepared_files: list[PreparedFile] = []
    for file_index, uploaded_file in enumerate(uploaded_files):
        manual_header_row = manual_header_rows.get(
            f"{upload_key}-{file_index}"
        )
        if manual_header_row is None:
            single_file_batch = prepare_files([uploaded_file])
        else:
            single_file_batch = prepare_files(
                [uploaded_file],
                header_row=manual_header_row,
            )
        if len(single_file_batch.files) != 1:
            raise RuntimeError(
                f"Expected one preparation result for {uploaded_file.name!r}."
            )
        prepared_files.append(
            replace(single_file_batch.files[0], file_index=file_index)
        )
    return PreparedBatchResult(files=tuple(prepared_files))


def _project_result(prepared_file: PreparedFile) -> ProjectIdentityResult | None:
    if (
        prepared_file.source_dataframe is None
        or prepared_file.schema_validation is None
    ):
        return None
    return validate_project_identity(
        prepared_file.source_dataframe,
        prepared_file.schema_validation.mapping_result,
        workbook_name=prepared_file.filename,
    )


def _with_circle_project_assignment(
    prepared_file: PreparedFile,
) -> PreparedFile:
    if (
        prepared_file.source_dataframe is None
        or prepared_file.schema_validation is None
    ):
        return prepared_file

    mapping_result = prepared_file.schema_validation.mapping_result
    normalization = normalize_project_values(
        prepared_file.source_dataframe,
        mapping_result,
    )
    assignment = apply_circle_project_assignment(
        normalization.dataframe,
        mapping_result,
    )
    if not normalization.normalizations and not assignment.assigned_row_positions:
        return prepared_file

    schema = validate_dataframe_schema(
        assignment.dataframe,
        workbook_name=prepared_file.filename,
    )
    if schema.status is SchemaStatus.INVALID:
        status = FileProcessingStatus.INVALID_SCHEMA
    elif schema.status is SchemaStatus.REVIEW_REQUIRED:
        status = FileProcessingStatus.PENDING_MAPPING_APPROVAL
    else:
        status = FileProcessingStatus.READY
    return replace(
        prepared_file,
        source_dataframe=assignment.dataframe,
        schema_validation=schema,
        status=status,
        error=None,
        automatic_project_rows=assignment.assigned_row_positions,
        automatic_project_normalizations=(
            prepared_file.automatic_project_normalizations
            + normalization.normalizations
        ),
    )


def _with_project_decision(
    prepared_file: PreparedFile,
    decision: dict[str, Any] | None,
) -> PreparedFile:
    if (
        decision is None
        or prepared_file.source_dataframe is None
        or prepared_file.schema_validation is None
        or decision.get("action") == "rejected"
    ):
        return prepared_file

    try:
        mapping_result = prepared_file.schema_validation.mapping_result
        current_project_result = validate_project_identity(
            prepared_file.source_dataframe,
            mapping_result,
            workbook_name=prepared_file.filename,
        )
        if (
            decision.get("action") == "assignment"
            and current_project_result.status
            not in (
                ProjectIdentityStatus.MISSING_COLUMN,
                ProjectIdentityStatus.MISSING_VALUES,
            )
        ):
            return prepared_file
        if (
            decision.get("action") == "correction"
            and current_project_result.status
            in (ProjectIdentityStatus.VALID, ProjectIdentityStatus.NO_RECORDS)
        ):
            return prepared_file
        if decision["action"] == "assignment":
            corrected_dataframe = apply_project_assignment(
                prepared_file.source_dataframe,
                mapping_result,
                decision["value"],
                workbook_name=prepared_file.filename,
            )
        elif decision["action"] == "correction":
            corrected_dataframe = apply_project_value_corrections(
                prepared_file.source_dataframe,
                mapping_result,
                decision["corrections"],
            )
        else:
            raise ValueError("Unknown Project resolution decision.")
        schema = validate_dataframe_schema(
            corrected_dataframe,
            workbook_name=prepared_file.filename,
        )
    except (KeyError, TypeError, ValueError) as exc:
        return replace(
            prepared_file,
            status=FileProcessingStatus.FAILED,
            error=f"Could not apply the approved Project resolution: {exc}",
        )

    if schema.status is SchemaStatus.INVALID:
        status = FileProcessingStatus.INVALID_SCHEMA
    elif schema.status is SchemaStatus.REVIEW_REQUIRED:
        status = FileProcessingStatus.PENDING_MAPPING_APPROVAL
    else:
        status = FileProcessingStatus.READY
    return replace(
        prepared_file,
        source_dataframe=corrected_dataframe,
        schema_validation=schema,
        status=status,
        error=None,
    )


def _project_decision_key(
    upload_key: str,
    file_index: int,
    header_row: int | None,
) -> str:
    return f"project-decision-{upload_key}-{file_index}-{header_row}"


def _is_file_ready(prepared_file: PreparedFile) -> bool:
    project_result = _project_result(prepared_file)
    return (
        prepared_file.status is FileProcessingStatus.READY
        and prepared_file.schema_validation is not None
        and prepared_file.schema_validation.status is SchemaStatus.VALID
        and project_result is not None
        and project_result.status
        in (ProjectIdentityStatus.VALID, ProjectIdentityStatus.NO_RECORDS)
    )


def _overall_status(
    prepared_file: PreparedFile,
    project_result: ProjectIdentityResult | None,
) -> str:
    schema = prepared_file.schema_validation
    if prepared_file.status is FileProcessingStatus.PENDING_HEADER_REVIEW:
        return "REVIEW REQUIRED"
    if (
        prepared_file.status is FileProcessingStatus.FAILED
        or schema is None
        or schema.status is SchemaStatus.INVALID
    ):
        return "INVALID"
    if project_result is None or project_result.status in (
        ProjectIdentityStatus.INVALID_VALUES,
        ProjectIdentityStatus.INCONSISTENT_VALUES,
        ProjectIdentityStatus.CONFLICTING_COLUMNS,
    ):
        return "INVALID"
    if (
        schema.status is SchemaStatus.REVIEW_REQUIRED
        or project_result.status
        not in (ProjectIdentityStatus.VALID, ProjectIdentityStatus.NO_RECORDS)
    ):
        return "REVIEW REQUIRED"
    return "VALID"


def _render_project_resolution_controls(
    prepared_file: PreparedFile,
    decision_key: str,
    decisions: dict[str, dict[str, Any]],
) -> None:
    project_result = _project_result(prepared_file)
    dataframe = prepared_file.source_dataframe
    schema = prepared_file.schema_validation
    if project_result is None or dataframe is None or schema is None:
        return

    decision = decisions.get(decision_key)
    if (
        prepared_file.automatic_project_normalizations
        and project_result.status
        in (ProjectIdentityStatus.VALID, ProjectIdentityStatus.NO_RECORDS)
    ):
        return
    if decision and decision.get("action") == "rejected":
        st.warning(
            "The Project correction was rejected. Original Project values remain "
            "unchanged."
        )
        return
    if decision and decision.get("action") == "assignment":
        if (
            prepared_file.automatic_project_rows
            and project_result.status is ProjectIdentityStatus.VALID
        ):
            return
        st.success(
            f"Project assignment {decision['value']!r} approved and revalidated."
        )
        st.selectbox(
            "Project assignment",
            options=("", *APPROVED_PROJECT_VALUES),
            index=APPROVED_PROJECT_VALUES.index(decision["value"]) + 1,
            format_func=lambda value: value or "Select a project",
            key=f"{decision_key}-assignment",
            disabled=True,
        )
        return
    if decision and decision.get("action") == "correction":
        for original_value, suggested_value in decision["corrections"].items():
            st.success(
                f"Approved Project correction: {original_value!r} → "
                f"{suggested_value!r}; the in-memory copy was revalidated."
            )
        return

    if project_result.status in (
        ProjectIdentityStatus.MISSING_COLUMN,
        ProjectIdentityStatus.MISSING_VALUES,
    ):
        st.markdown(
            "**Project data is missing. Choose and approve an assignment for "
            "the missing values.**"
        )
        selected_project = st.selectbox(
            "Project assignment",
            options=("", *APPROVED_PROJECT_VALUES),
            format_func=lambda value: value or "Select a project",
            key=f"{decision_key}-assignment",
        )
        if st.button(
            f"Approve Project assignment for {prepared_file.filename}",
            key=f"{decision_key}-approve-assignment",
            disabled=not selected_project,
        ):
            decisions[decision_key] = {
                "action": "assignment",
                "value": selected_project,
            }
            st.rerun()
        return

    suggestions = suggest_project_value_corrections(
        dataframe,
        schema.mapping_result,
    )
    if suggestions:
        st.markdown("**Project value correction requires explicit approval.**")
        for suggestion_index, suggestion in enumerate(suggestions):
            st.write(
                {
                    "Original value": suggestion.original_value,
                    "Suggested value": suggestion.suggested_value,
                    "Data rows": suggestion.row_positions,
                }
            )
            approve_col, reject_col = st.columns(2)
            if approve_col.button(
                f"Approve suggested correction for {prepared_file.filename}",
                key=f"{decision_key}-approve-correction-{suggestion_index}",
            ):
                decisions[decision_key] = {
                    "action": "correction",
                    "corrections": {
                        suggestion.original_value: suggestion.suggested_value
                    },
                }
                st.rerun()
            if reject_col.button(
                f"Reject suggested correction for {prepared_file.filename}",
                key=f"{decision_key}-reject-correction-{suggestion_index}",
            ):
                decisions[decision_key] = {"action": "rejected"}
                st.rerun()


def _render_prepared_file(
    prepared_file: PreparedFile,
    decision_key: str,
    decisions: dict[str, dict[str, Any]],
    header_key: str,
    manual_header_rows: dict[str, int],
    header_review_candidates: dict[str, tuple[int, ...]],
) -> None:
    project_result = _project_result(prepared_file)
    overall_status = _overall_status(prepared_file, project_result)
    with st.expander(
        f"{overall_status} | {prepared_file.filename}",
        expanded=overall_status != "VALID",
    ):
        dataframe = prepared_file.source_dataframe
        row_count = len(dataframe) if dataframe is not None else "Unavailable"
        st.write(f"**Rows detected:** {row_count}")
        if prepared_file.header_row is not None:
            st.write(f"**Excel header row:** {prepared_file.header_row}")
        elif prepared_file.header_candidates:
            st.write(
                "**Excel header row:** Manual review required "
                f"({', '.join(map(str, prepared_file.header_candidates))})"
            )
        elif prepared_file.error == "Header not detected within the first 5 rows.":
            st.write("**Excel header row:** Not detected")
        else:
            st.write("**Excel header row:** Unavailable")

        schema = prepared_file.schema_validation
        if schema is None:
            st.write("**Schema status:** Unavailable")
            st.write("**Missing columns:** Unavailable")
        else:
            st.write(f"**Schema status:** {schema.status.value}")
            missing_columns = schema.missing_columns
            st.write(
                "**Missing columns:** "
                + (", ".join(missing_columns) if missing_columns else "None")
            )
            if schema.unexpected_columns:
                st.write(
                    "**Extra/unmapped columns:** "
                    + ", ".join(schema.unexpected_columns)
                )
            if schema.duplicate_source_columns:
                st.error(
                    "Duplicate source headers: "
                    + ", ".join(schema.duplicate_source_columns)
                )
            if schema.conflicting_targets:
                st.error(
                    "Conflicting mapping targets: "
                    + ", ".join(schema.conflicting_targets)
                )
            if schema.mapping_result.suggestions:
                st.markdown("**Column-name suggestions (not applied):**")
                for suggestion in schema.mapping_result.suggestions:
                    standard_name = suggestion.target_column or "Ambiguous"
                    st.write(
                        f"- Source `{suggestion.original_column}` → "
                        f"`{standard_name}`; candidates: "
                        f"{', '.join(suggestion.candidate_targets) or 'None'}"
                    )

        if project_result is None:
            st.write("**Project identity status:** Unavailable")
        else:
            project_label = project_result.status.value
            if project_result.project:
                project_label += f" ({project_result.project})"
            st.write(f"**Project identity status:** {project_label}")
            if project_result.mixed_projects_allowed:
                st.info(
                    "Mixed canonical Project values ('4G Satu' and 'LWE') "
                    "were allowed because the filename starts with "
                    "'RCA_Consolidation_'."
                )
            if prepared_file.automatic_project_normalizations:
                st.info(
                    "Recognized 4G Project values were automatically normalized "
                    "to '4G Satu' in memory; no approval was required."
                )
                header_row = prepared_file.header_row or 1
                normalization_rows = [
                    {
                        "Source filename": prepared_file.filename,
                        "Original Project value": normalization.original_value,
                        "Normalized Project value": normalization.normalized_value,
                        "Data row positions": normalization.row_positions,
                        "Excel row positions": tuple(
                            header_row + row_position
                            for row_position in normalization.row_positions
                        ),
                    }
                    for normalization in prepared_file.automatic_project_normalizations
                ]
                st.dataframe(
                    pd.DataFrame(normalization_rows),
                    hide_index=True,
                    width="stretch",
                )
            if prepared_file.automatic_project_rows:
                st.success(
                    "Project automatically assigned as '4G Satu' from "
                    "Circle for data rows "
                    f"{list(prepared_file.automatic_project_rows)}."
                )
            for finding in project_result.findings:
                st.warning(finding)
            if project_result.status in (
                ProjectIdentityStatus.MISSING_COLUMN,
                ProjectIdentityStatus.MISSING_VALUES,
            ):
                st.warning(
                    "Explicit Project resolution is required for values not "
                    "identified from Circle."
                )
            elif project_result.status in (
                ProjectIdentityStatus.INVALID_VALUES,
                ProjectIdentityStatus.INCONSISTENT_VALUES,
            ):
                st.error(
                    "Resolve unsupported or inconsistent Project values before "
                    "consolidation. Only recognized suggestions can be approved."
                )
            decision = decisions.get(decision_key)
            if project_result.status in (
                ProjectIdentityStatus.MISSING_COLUMN,
                ProjectIdentityStatus.MISSING_VALUES,
                ProjectIdentityStatus.INVALID_VALUES,
                ProjectIdentityStatus.INCONSISTENT_VALUES,
                ProjectIdentityStatus.MAPPING_REVIEW_REQUIRED,
                ProjectIdentityStatus.CONFLICTING_COLUMNS,
            ) or (
                decision is not None
                and decision.get("action") in ("assignment", "correction")
            ):
                _render_project_resolution_controls(
                    prepared_file,
                    decision_key,
                    decisions,
                )
        if prepared_file.error:
            if prepared_file.status is FileProcessingStatus.PENDING_HEADER_REVIEW:
                st.warning(prepared_file.error)
            else:
                st.error(prepared_file.error)
        candidate_rows = (
            prepared_file.header_candidates
            or header_review_candidates.get(header_key, ())
        )
        if candidate_rows:
            selected_header_row = st.selectbox(
                f"Header row to use for {prepared_file.filename}",
                options=candidate_rows,
                key=f"header-candidate-{header_key}",
            )
            if st.button(
                f"Use selected header row for {prepared_file.filename}",
                key=f"use-header-{header_key}",
            ):
                manual_header_rows[header_key] = int(selected_header_row)
                st.rerun()


def _bucket_validation_for_file(
    prepared_file: PreparedFile,
    *,
    reporting_date: date | None = None,
) -> tuple[BucketValidationResult | None, str | None]:
    if prepared_file.classified_dataframe is None:
        return None, "Classified workbook data is unavailable."
    dataframe = prepared_file.classified_dataframe
    header_row = prepared_file.header_row or 1
    try:
        if reporting_date is None:
            result = validate_bucket_combinations(
                dataframe,
                source_filename=prepared_file.filename,
                header_row=header_row,
            )
            return result, None

        pos_by_index = {idx: pos for pos, idx in enumerate(dataframe.index)}
        filtered_df = filter_rca_records(dataframe, reporting_date).dataframe
        filtered_result = validate_bucket_combinations(
            filtered_df,
            source_filename=prepared_file.filename,
            header_row=header_row,
        )
        remapped_issues = tuple(
            replace(
                issue,
                excel_row_number=(
                    header_row
                    + pos_by_index[
                        filtered_df.index[issue.excel_row_number - header_row - 1]
                    ]
                    + 1
                ),
            )
            for issue in filtered_result.issues
        )
        return (
            replace(filtered_result, issues=remapped_issues),
            None,
        )
    except ValueError as exc:
        return None, str(exc)


_BUCKET_ISSUE_DISPLAY_COLUMNS = (
    "Source filename",
    "Excel row number",
    "Date",
    "Site ID",
    "Site Name",
    "Project",
    "Circle",
    "OA",
    "BA",
    "O&M Start (Yes/No)",
    "Outage Min.",
    "Final Bucket",
    "Bucket - 2",
    "RCA",
    "Error reason",
)
_BUCKET_COLUMN_WIDTHS: dict[str, tuple[int, int]] = {
    "Source filename": (210, 170),
    "Excel row number": (110, 95),
    "Date": (115, 100),
    "Site ID": (145, 120),
    "Site Name": (165, 140),
    "Project": (110, 95),
    "Circle": (125, 105),
    "OA": (125, 100),
    "BA": (125, 100),
    "O&M Start (Yes/No)": (115, 100),
    "Outage Min.": (110, 95),
    "Final Bucket": (175, 150),
    "Bucket - 2": (185, 160),
    "RCA": (240, 200),
    "Error reason": (340, 260),
}
_BUCKET_CHECKLIST_FILTER_COLUMNS = frozenset(
    {
        "Source filename",
        "Date",
        "Site ID",
        "Site Name",
        "Project",
        "Circle",
        "OA",
        "BA",
        "O&M Start (Yes/No)",
        "Final Bucket",
        "Bucket - 2",
        "RCA",
        "Error reason",
    }
)


def _excel_checklist_filter_jscode(
    display_labels_by_col: dict[str, dict[str, str]] | None = None,
) -> Any:
    labels_json = json.dumps(display_labels_by_col or {})
    return JsCode(
        f"""
        class ExcelChecklistFilter {{
            init(params) {{
                this.params = params;
                this.colId = params.column.getColId();
                const allLabelMaps = {labels_json};
                this.labelMap = allLabelMaps[this.colId] || {{}};
                this.selectedValues = null;
                this.allValues = [];
                this.searchText = "";

                this.eGui = document.createElement("div");
                this.eGui.style.cssText = "padding:8px;width:280px;font-family:sans-serif;font-size:12px;";

                this.searchInput = document.createElement("input");
                this.searchInput.type = "text";
                this.searchInput.placeholder = "Search values...";
                this.searchInput.style.cssText = "width:100%;box-sizing:border-box;padding:4px 6px;margin-bottom:6px;border:1px solid #cbd5e1;border-radius:4px;";
                this.searchInput.addEventListener("input", () => {{
                    this.searchText = this.searchInput.value.trim().toLowerCase();
                    this._renderList();
                }});
                this.eGui.appendChild(this.searchInput);

                const selectAllLabel = document.createElement("label");
                selectAllLabel.style.cssText = "display:flex;align-items:center;gap:6px;padding:3px 2px;font-weight:600;border-bottom:1px solid #e2e8f0;margin-bottom:4px;cursor:pointer;";
                this.selectAllCheckbox = document.createElement("input");
                this.selectAllCheckbox.type = "checkbox";
                this.selectAllCheckbox.checked = true;
                this.selectAllCheckbox.addEventListener("change", () => {{
                    this.selectedValues = this.selectAllCheckbox.checked ? null : new Set();
                    this._renderList();
                    this.params.filterChangedCallback();
                }});
                selectAllLabel.appendChild(this.selectAllCheckbox);
                selectAllLabel.appendChild(document.createTextNode("(Select All)"));
                this.eGui.appendChild(selectAllLabel);

                this.listContainer = document.createElement("div");
                this.listContainer.style.cssText = "max-height:200px;overflow-y:auto;";
                this.eGui.appendChild(this.listContainer);

                this._refreshValues();
            }}

            _displayLabel(val) {{
                const raw = String(val);
                const trimmed = raw.trim();
                const collapsed = trimmed.replace(/\\s+/g, " ");
                return this.labelMap[raw] || this.labelMap[trimmed] || this.labelMap[collapsed] || val;
            }}

            _refreshValues() {{
                const uniqueSet = new Set();
                const filterModel = (this.params.api.getFilterModel && this.params.api.getFilterModel()) || {{}};
                const otherCols = Object.keys(filterModel).filter((id) => id !== this.colId);
                const otherInstances = [];
                let canCheckOthers = true;
                for (const otherId of otherCols) {{
                    const inst = this.params.api.getFilterInstance ? this.params.api.getFilterInstance(otherId) : null;
                    if (inst && typeof inst.doesFilterPass === "function") {{
                        otherInstances.push(inst);
                    }} else {{
                        canCheckOthers = false;
                        break;
                    }}
                }}

                const collectFromNode = (node) => {{
                    const raw = node.data ? node.data[this.colId] : null;
                    if (raw !== null && raw !== undefined) {{
                        const text = String(raw);
                        if (text.trim() !== "") {{
                            uniqueSet.add(text);
                        }}
                    }}
                }};

                if (otherCols.length === 0) {{
                    this.params.api.forEachNode(collectFromNode);
                }} else if (canCheckOthers) {{
                    this.params.api.forEachNode((node) => {{
                        if (otherInstances.every((inst) => inst.doesFilterPass({{ node, data: node.data }}))) {{
                            collectFromNode(node);
                        }}
                    }});
                }} else if (this.params.api.forEachNodeAfterFilter) {{
                    this.params.api.forEachNodeAfterFilter(collectFromNode);
                }} else {{
                    this.params.api.forEachNode(collectFromNode);
                }}

                this.allValues = Array.from(uniqueSet).sort((a, b) => a.localeCompare(b));
                this._renderList();
            }}

            _renderList() {{
                if (!this.listContainer) return;
                this.listContainer.innerHTML = "";
                const allChecked =
                    this.selectedValues === null ||
                    (this.allValues.length > 0 && this.selectedValues.size === this.allValues.length);
                this.selectAllCheckbox.checked = allChecked;

                const visibleValues = this.allValues.filter((val) =>
                    !this.searchText ||
                    val.toLowerCase().includes(this.searchText) ||
                    this._displayLabel(val).toLowerCase().includes(this.searchText)
                );
                for (const val of visibleValues) {{
                    const rowLabel = document.createElement("label");
                    rowLabel.style.cssText = "display:flex;align-items:center;gap:6px;padding:2px;cursor:pointer;white-space:nowrap;";
                    const cb = document.createElement("input");
                    cb.type = "checkbox";
                    cb.checked = this.selectedValues === null || this.selectedValues.has(val);
                    cb.addEventListener("change", () => {{
                        if (this.selectedValues === null) {{
                            this.selectedValues = new Set(this.allValues);
                        }}
                        if (cb.checked) {{
                            this.selectedValues.add(val);
                        }} else {{
                            this.selectedValues.delete(val);
                        }}
                        if (this.selectedValues.size === this.allValues.length) {{
                            this.selectedValues = null;
                        }}
                        this.selectAllCheckbox.checked = this.selectedValues === null;
                        this.params.filterChangedCallback();
                    }});
                    rowLabel.appendChild(cb);
                    rowLabel.appendChild(document.createTextNode(this._displayLabel(val)));
                    this.listContainer.appendChild(rowLabel);
                }}
            }}

            getGui() {{
                return this.eGui;
            }}

            doesFilterPass(params) {{
                if (this.selectedValues === null) return true;
                const raw = params.data ? params.data[this.colId] : null;
                const text = raw === null || raw === undefined ? "" : String(raw);
                return this.selectedValues.has(text);
            }}

            isFilterActive() {{
                return this.selectedValues !== null;
            }}

            getModel() {{
                return this.selectedValues === null
                    ? null
                    : {{ values: Array.from(this.selectedValues) }};
            }}

            setModel(model) {{
                if (!model || !Array.isArray(model.values)) {{
                    this.selectedValues = null;
                }} else {{
                    this.selectedValues = new Set(model.values);
                }}
                this._renderList();
            }}

            afterGuiAttached() {{
                this._refreshValues();
                if (this.searchInput) {{
                    this.searchInput.focus();
                }}
            }}
        }}
        """
    )
_BUCKET_READ_ONLY_COLUMNS = (
    "Source filename",
    "Excel row number",
    "Error reason",
)


def _coerce_excel_row(value: object) -> int | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _extract_aggrid_selected_targets(raw_selected: Any) -> list[tuple[str, int]]:
    if isinstance(raw_selected, pd.DataFrame):
        records = raw_selected.to_dict("records")
    elif isinstance(raw_selected, list):
        records = [item for item in raw_selected if isinstance(item, dict)]
    else:
        return []
    targets: list[tuple[str, int]] = []
    for record in records:
        filename = record.get("Source filename")
        excel_row = _coerce_excel_row(record.get("Excel row number"))
        if filename is not None and excel_row is not None:
            cleaned_name = str(filename).strip()
            if cleaned_name:
                targets.append((cleaned_name, excel_row))
    return targets


def _with_bucket_overrides(
    prepared_file: PreparedFile,
    bucket_overrides: dict[tuple[str, int], dict[str, object]],
) -> PreparedFile:
    if prepared_file.classified_dataframe is None or not bucket_overrides:
        return prepared_file
    target_name = prepared_file.filename.strip()
    file_overrides = {
        excel_row: updates
        for (filename, excel_row), updates in bucket_overrides.items()
        if filename.strip() == target_name
    }
    if not file_overrides:
        return prepared_file
    updated_df = apply_bucket_overrides(
        prepared_file.classified_dataframe,
        file_overrides,
        header_row=prepared_file.header_row or 1,
    )
    return replace(prepared_file, classified_dataframe=updated_df)


def _with_om_start_overrides(
    prepared_file: PreparedFile,
    om_start_overrides: dict[tuple[str, int], str],
) -> PreparedFile:
    if prepared_file.classified_dataframe is None or not om_start_overrides:
        return prepared_file
    target_name = prepared_file.filename.strip()
    file_overrides = {
        excel_row: value
        for (filename, excel_row), value in om_start_overrides.items()
        if filename.strip() == target_name
    }
    if not file_overrides:
        return prepared_file
    updated_df = apply_om_start_overrides(
        prepared_file.classified_dataframe,
        file_overrides,
        header_row=prepared_file.header_row or 1,
    )
    return replace(prepared_file, classified_dataframe=updated_df)


def _format_bucket_issue_value(value: object, column: str) -> object:
    try:
        if bool(pd.isna(value)):
            return "—"
    except (TypeError, ValueError):
        pass

    if isinstance(value, str) and not value.strip():
        return "—"
    if column == "Date":
        if isinstance(value, (date, datetime, pd.Timestamp)):
            return value.strftime("%Y-%m-%d")
        if isinstance(value, str):
            try:
                return pd.to_datetime(value.strip(), errors="raise").strftime(
                    "%Y-%m-%d"
                )
            except (TypeError, ValueError, OverflowError):
                return value.strip()
    return value


def _bucket_issue_row_context(
    prepared_file: PreparedFile,
    excel_row_number: int,
) -> dict[str, object]:
    dataframe = prepared_file.classified_dataframe
    if dataframe is None:
        raise ValueError(
            f"Classified data is unavailable for {prepared_file.filename!r}."
        )
    header_row = prepared_file.header_row or 1
    row_position = excel_row_number - header_row - 1
    if not 0 <= row_position < len(dataframe):
        raise ValueError(
            f"Excel row {excel_row_number} is outside the classified data "
            f"for {prepared_file.filename!r}."
        )
    source_row = dataframe.iloc[row_position]
    return {
        column: _format_bucket_issue_value(source_row.get(column), column)
        for column in MANDATORY_COLUMNS
    }


def _push_bucket_undo_snapshot(
    undo_stack: list[dict[tuple[str, int], dict[str, object]]],
    bucket_overrides: dict[tuple[str, int], dict[str, object]],
    *,
    max_entries: int = 25,
) -> None:
    snapshot = {key: dict(values) for key, values in bucket_overrides.items()}
    undo_stack.append(snapshot)
    if len(undo_stack) > max_entries:
        del undo_stack[:-max_entries]


def _build_file_status_labels(
    prepared_files: tuple[PreparedFile, ...],
    bucket_results: list[tuple[BucketValidationResult | None, str | None]],
) -> dict[str, str]:
    labels: dict[str, str] = {}
    for prepared_file, (result, _) in zip(
        prepared_files,
        bucket_results,
        strict=True,
    ):
        if result is None:
            continue
        raw_name = str(prepared_file.filename)
        clean_name = raw_name.strip()
        collapsed_name = " ".join(clean_name.split())
        if result.invalid_records == 0:
            label = f"✅ {clean_name} ({result.valid_records:,} valid)"
        else:
            label = (
                f"⚠️ {clean_name} ({result.valid_records:,} valid, "
                f"{result.invalid_records:,} invalid)"
            )
        labels[raw_name] = label
        labels[clean_name] = label
        labels[collapsed_name] = label
    return labels


def _render_full_workbook_health_summary(
    corrected_batch: PreparedBatchResult,
) -> None:
    st.subheader("Full-Workbook Health Summary")
    health_rows: list[dict[str, object]] = []
    for prepared_file in corrected_batch.files:
        df = prepared_file.classified_dataframe
        if df is None:
            health_rows.append(
                {
                    "Filename": prepared_file.filename,
                    "Total rows": "Unavailable",
                    "Date range": "Unavailable",
                    "Valid records": "Unavailable",
                    "Invalid bucket records": "Unavailable",
                    "Status": "Unavailable",
                }
            )
            continue

        header_row = prepared_file.header_row or 1
        bucket_result = validate_bucket_combinations(
            df,
            source_filename=prepared_file.filename,
            header_row=header_row,
        )
        parsed_dates: list[date] = []
        invalid_date_count = 0
        for val in df["Date"].tolist():
            if is_blank_value(val):
                invalid_date_count += 1
            else:
                parsed = _parse_calendar_date(val)
                if parsed is None:
                    invalid_date_count += 1
                else:
                    parsed_dates.append(parsed)

        date_range = (
            f"{min(parsed_dates).isoformat()} to {max(parsed_dates).isoformat()}"
            if parsed_dates
            else "No valid dates"
        )

        invalid_outage_count = 0
        for val in df["Outage Min."].tolist():
            if is_blank_value(val) or isinstance(val, bool):
                invalid_outage_count += 1
            else:
                try:
                    float(val)
                except (TypeError, ValueError):
                    invalid_outage_count += 1

        error_dates: set[str] = set()
        for issue in bucket_result.issues:
            row_pos = issue.excel_row_number - header_row - 1
            if 0 <= row_pos < len(df):
                d = _parse_calendar_date(df["Date"].iloc[row_pos])
                error_dates.add(d.isoformat() if d is not None else "Invalid/Blank Date")
        sorted_error_dates = sorted(error_dates)

        if bucket_result.invalid_records == 0 and invalid_date_count == 0 and invalid_outage_count == 0:
            status_text = f"✅ All valid ({bucket_result.valid_records:,} valid)"
        else:
            parts: list[str] = []
            if bucket_result.invalid_records > 0:
                date_preview = ", ".join(sorted_error_dates[:6])
                if len(sorted_error_dates) > 6:
                    date_preview += f" (+{len(sorted_error_dates) - 6} more)"
                parts.append(
                    f"⚠️ {bucket_result.invalid_records:,} invalid across "
                    f"{len(sorted_error_dates)} date(s)"
                    + (f" [{date_preview}]" if date_preview else "")
                )
            else:
                parts.append(f"✅ Buckets valid ({bucket_result.valid_records:,})")
            if invalid_date_count > 0:
                parts.append(f"{invalid_date_count:,} blank/invalid Date")
            if invalid_outage_count > 0:
                parts.append(f"{invalid_outage_count:,} blank/non-numeric Outage Min.")
            status_text = " | ".join(parts)

        health_rows.append(
            {
                "Filename": prepared_file.filename,
                "Total rows": len(df),
                "Date range": date_range,
                "Valid records": bucket_result.valid_records,
                "Invalid bucket records": bucket_result.invalid_records,
                "Status": status_text,
            }
        )
    st.dataframe(health_rows, hide_index=True, width="stretch")


def _render_update_download_controls(
    prepared_files: tuple[PreparedFile, ...],
    uploaded_bytes_by_name: dict[str, bytes] | None,
    bucket_overrides: dict[tuple[str, int], dict[str, object]],
    om_start_overrides: dict[tuple[str, int], str] | None,
    upload_key: str,
) -> None:
    if not uploaded_bytes_by_name or not prepared_files:
        return

    om_overrides = om_start_overrides or {}

    def _edited_row_count(filename: str) -> int:
        clean = filename.strip()
        rows = {
            row for (fn, row) in bucket_overrides if str(fn).strip() == clean
        } | {
            row for (fn, row) in om_overrides if str(fn).strip() == clean
        }
        return len(rows)

    st.markdown("**Update & Download Uploaded Sheet**")
    excel_mime = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    if len(prepared_files) == 1:
        pf = prepared_files[0]
        raw_bytes = uploaded_bytes_by_name.get(pf.filename.strip())
        edited_count = _edited_row_count(pf.filename)
        if edited_count > 0 and raw_bytes is not None:
            patched_bytes = patch_uploaded_workbook_bytes(
                raw_bytes,
                header_row=pf.header_row or 1,
                bucket_overrides=bucket_overrides,
                om_start_overrides=om_overrides,
                filename=pf.filename,
                is_xlsm=pf.filename.lower().endswith(".xlsm"),
            )
            st.download_button(
                f"Download Updated {pf.filename} ({edited_count} row(s) updated)",
                data=patched_bytes,
                file_name=f"Updated_{pf.filename}",
                mime=excel_mime,
                key=f"download-updated-sheet-{upload_key}",
            )
        else:
            st.button(
                f"Download Updated {pf.filename} (0 rows edited)",
                disabled=True,
                key=f"download-updated-disabled-{upload_key}",
            )
        return

    edited_files = [
        (pf, cnt)
        for pf in prepared_files
        if (cnt := _edited_row_count(pf.filename)) > 0
        and pf.filename.strip() in uploaded_bytes_by_name
    ]
    if not edited_files:
        st.caption(
            "Edit one or more rows above (or sync O&M Start) to download an "
            "updated copy of an uploaded workbook."
        )
        return

    by_name = {pf.filename: (pf, cnt) for pf, cnt in edited_files}
    chosen_name = st.selectbox(
        "Select edited workbook to download",
        options=[pf.filename for pf, _ in edited_files],
        key=f"download-updated-select-{upload_key}",
    )
    chosen_pf, chosen_cnt = by_name[chosen_name]
    patched_bytes = patch_uploaded_workbook_bytes(
        uploaded_bytes_by_name[chosen_pf.filename.strip()],
        header_row=chosen_pf.header_row or 1,
        bucket_overrides=bucket_overrides,
        om_start_overrides=om_overrides,
        filename=chosen_pf.filename,
        is_xlsm=chosen_pf.filename.lower().endswith(".xlsm"),
    )
    st.download_button(
        f"Download Updated {chosen_pf.filename} ({chosen_cnt} row(s) updated)",
        data=patched_bytes,
        file_name=f"Updated_{chosen_pf.filename}",
        mime=excel_mime,
        key=f"download-updated-sheet-{upload_key}",
    )


def _render_bucket_validation(
    prepared_files: tuple[PreparedFile, ...],
    bucket_overrides: dict[tuple[str, int], dict[str, object]],
    upload_key: str,
    *,
    reporting_date: date | None = None,
    uploaded_bytes_by_name: dict[str, bytes] | None = None,
    om_start_overrides: dict[tuple[str, int], str] | None = None,
) -> None:
    bucket_results = [
        _bucket_validation_for_file(prepared_file, reporting_date=reporting_date)
        for prepared_file in prepared_files
    ]
    st.subheader("Bucket Validation")
    if reporting_date is not None:
        st.caption(
            f"Showing Bucket Validation for Reporting Date: **{reporting_date.isoformat()}**"
        )
    file_rows = []
    available_results: list[BucketValidationResult] = []
    file_status_labels = _build_file_status_labels(prepared_files, bucket_results)
    issues_by_record: dict[tuple[str, int], dict[str, Any]] = {}
    for prepared_file, (result, error) in zip(
        prepared_files,
        bucket_results,
        strict=True,
    ):
        if result is None:
            file_rows.append(
                {
                    "Filename": prepared_file.filename,
                    "Valid records": "Unavailable",
                    "Invalid records": "Unavailable",
                    "Details": error or "Bucket validation unavailable.",
                }
            )
            continue
        available_results.append(result)
        total_records = result.valid_records + result.invalid_records
        if result.invalid_records == 0:
            details_label = f"✅ All valid ({result.valid_records:,} valid)"
        else:
            details_label = (
                f"⚠️ {result.invalid_records:,} invalid of {total_records:,} total "
                f"({result.valid_records:,} valid)"
            )
        file_rows.append(
            {
                "Filename": prepared_file.filename,
                "Valid records": result.valid_records,
                "Invalid records": result.invalid_records,
                "Details": details_label,
            }
        )
        for issue in result.issues:
            key = (issue.source_filename, issue.excel_row_number)
            record = issues_by_record.setdefault(
                key,
                {
                    "Source filename": issue.source_filename,
                    "Excel row number": issue.excel_row_number,
                    **_bucket_issue_row_context(
                        prepared_file,
                        issue.excel_row_number,
                    ),
                    "Error reason": [],
                },
            )
            record["Error reason"].append(issue.reason)

    st.write(
        {
            "Complete batch — valid records": sum(
                result.valid_records for result in available_results
            ),
            "Complete batch — invalid records": sum(
                result.invalid_records for result in available_results
            ),
        }
    )
    st.dataframe(file_rows, hide_index=True, width="stretch")
    tracked_rows: set[tuple[str, int]] = st.session_state.setdefault(
        "bucket_tracked_rows_by_upload", {}
    ).setdefault(upload_key, set())
    prepared_by_name = {pf.filename: pf for pf in prepared_files}
    for key in sorted(tracked_rows):
        if key in issues_by_record:
            continue
        pf = prepared_by_name.get(key[0])
        if pf is None or pf.classified_dataframe is None:
            continue
        try:
            row_context = _bucket_issue_row_context(pf, key[1])
        except ValueError:
            continue
        reasons = evaluate_bucket_pair(
            row_context.get("Final Bucket"),
            row_context.get("Bucket - 2"),
        )
        if reporting_date is not None and row_context.get("Date") != reporting_date.isoformat():
            continue
        issues_by_record[key] = {
            "Source filename": key[0],
            "Excel row number": key[1],
            **row_context,
            "Error reason": list(reasons) if reasons else ["Valid (Updated)"],
        }

    total_invalid = sum(result.invalid_records for result in available_results)
    if available_results and total_invalid == 0:
        st.success("All bucket combinations are valid.")

    if issues_by_record:
        all_issue_rows = sorted(
            [
                {
                    **{
                        column: record[column]
                        for column in _BUCKET_ISSUE_DISPLAY_COLUMNS
                        if column != "Error reason"
                    },
                    "Error reason": "; ".join(record["Error reason"]),
                }
                for record in issues_by_record.values()
            ],
            key=lambda row: (
                str(row["Source filename"]),
                int(row["Excel row number"]),
            ),
        )
        allowed_buckets = get_allowed_bucket_options()
        all_sub_buckets = list(get_all_sub_bucket_options())
        resolved_count = sum(
            1 for row in all_issue_rows if row["Error reason"] == "Valid (Updated)"
        )
        select_all_key = f"bucket-select-all-{upload_key}"
        editor_key = f"bucket-editor-{upload_key}"
        date_token = reporting_date.isoformat() if reporting_date is not None else "all"
        aggrid_ver_key = f"bucket-aggrid-ver-{upload_key}-{date_token}"
        hide_resolved_key = f"bucket-hide-resolved-toggle-{upload_key}"
        undo_stack_key = f"bucket-undo-stack-{upload_key}"
        undo_stack: list[dict[tuple[str, int], dict[str, object]]] = (
            st.session_state.setdefault(undo_stack_key, [])
        )
        aggrid_version = int(st.session_state.get(aggrid_ver_key, 0))
        hide_resolved = bool(st.session_state.get(hide_resolved_key, False))
        visible_issue_rows = [
            row
            for row in all_issue_rows
            if not (hide_resolved and row["Error reason"] == "Valid (Updated)")
        ]
        selected_targets: list[tuple[str, int]] = []

        ctrl_col1, ctrl_col2, ctrl_col3, _ = st.columns([1, 1.2, 1, 1.5])
        if ctrl_col1.button(
            "Clear All Filters",
            key=f"bucket-clear-filters-{upload_key}",
        ):
            st.session_state[aggrid_ver_key] = aggrid_version + 1
            st.session_state.pop(editor_key, None)
            st.rerun()

        toggle_label = (
            f"Show Resolved Rows ({resolved_count})"
            if hide_resolved
            else "Hide Resolved Rows"
        )
        if ctrl_col2.button(
            toggle_label,
            disabled=(not hide_resolved and resolved_count == 0),
            key=f"bucket-toggle-resolved-{upload_key}",
        ):
            st.session_state[hide_resolved_key] = not hide_resolved
            st.session_state[aggrid_ver_key] = aggrid_version + 1
            st.session_state.pop(editor_key, None)
            st.rerun()

        undo_label = f"Undo ({len(undo_stack)})" if undo_stack else "Undo"
        if ctrl_col3.button(
            undo_label,
            disabled=not undo_stack,
            key=f"bucket-undo-btn-{upload_key}",
        ):
            previous_overrides = undo_stack.pop()
            bucket_overrides.clear()
            bucket_overrides.update(previous_overrides)
            st.session_state[aggrid_ver_key] = aggrid_version + 1
            st.session_state.pop(editor_key, None)
            st.session_state.pop("consolidation_run", None)
            st.rerun()

        if _HAS_AGGRID:
            grid_df = pd.DataFrame(
                visible_issue_rows,
                columns=list(_BUCKET_ISSUE_DISPLAY_COLUMNS),
            )
            grid_df.insert(0, "Select", "")
            gb = GridOptionsBuilder.from_dataframe(grid_df)
            gb.configure_default_column(
                filter=True,
                floatingFilter=False,
                sortable=True,
                resizable=True,
                editable=False,
                wrapText=False,
            )
            gb.configure_grid_options(
                enableCellTextSelection=True,
                ensureDomOrder=True,
            )
            gb.configure_selection(
                selection_mode="multiple",
                use_checkbox=False,
                header_checkbox=False,
            )
            gb.configure_column(
                "Select",
                headerName="",
                width=55,
                minWidth=55,
                maxWidth=65,
                pinned="left",
                checkboxSelection=True,
                headerCheckboxSelection=True,
                headerCheckboxSelectionFilteredOnly=True,
                filter=False,
                sortable=False,
                resizable=False,
            )
            checklist_filter = _excel_checklist_filter_jscode(
                {"Source filename": file_status_labels}
            )
            for col_name, (col_width, col_min_width) in _BUCKET_COLUMN_WIDTHS.items():
                col_kwargs: dict[str, Any] = {
                    "width": col_width,
                    "minWidth": col_min_width,
                }
                if col_name in _BUCKET_CHECKLIST_FILTER_COLUMNS:
                    col_kwargs["filter"] = checklist_filter
                if col_name in MANDATORY_COLUMNS:
                    col_kwargs["editable"] = True
                if col_name == "Final Bucket":
                    col_kwargs.update(
                        {
                            "cellEditor": "agSelectCellEditor",
                            "cellEditorParams": {"values": list(allowed_buckets.keys())},
                        }
                    )
                elif col_name == "Bucket - 2":
                    col_kwargs.update(
                        {
                            "cellEditor": "agSelectCellEditor",
                            "cellEditorParams": {"values": all_sub_buckets},
                        }
                    )
                elif col_name == "RCA":
                    col_kwargs["tooltipField"] = "RCA"
                elif col_name == "Error reason":
                    col_kwargs["tooltipField"] = "Error reason"
                gb.configure_column(col_name, **col_kwargs)

            grid_response = AgGrid(
                grid_df,
                gridOptions=gb.build(),
                update_mode=(
                    GridUpdateMode.VALUE_CHANGED
                    | GridUpdateMode.SELECTION_CHANGED
                ),
                data_return_mode=DataReturnMode.AS_INPUT,
                fit_columns_on_grid_load=False,
                allow_unsafe_jscode=True,
                key=f"bucket-aggrid-{upload_key}-{date_token}-{aggrid_version}",
            )
            returned_data = grid_response.get("data")
            edited_df = (
                pd.DataFrame(returned_data)
                if returned_data is not None
                else grid_df
            )
            pending_inline_updates: list[tuple[tuple[str, int], dict[str, object]]] = []
            if len(edited_df) == len(grid_df):
                for idx in range(len(edited_df)):
                    orig_row = grid_df.iloc[idx]
                    new_row = edited_df.iloc[idx]
                    row_updates: dict[str, object] = {}
                    for col in MANDATORY_COLUMNS:
                        if str(new_row[col]) != str(orig_row[col]):
                            val = new_row[col]
                            row_updates[col] = "" if val == "—" else val
                    if row_updates:
                        excel_row = _coerce_excel_row(new_row["Excel row number"])
                        if excel_row is None:
                            continue
                        key = (str(new_row["Source filename"]).strip(), excel_row)
                        pending_inline_updates.append((key, row_updates))
            if pending_inline_updates:
                _push_bucket_undo_snapshot(undo_stack, bucket_overrides)
                for key, row_updates in pending_inline_updates:
                    existing = dict(bucket_overrides.get(key, {}))
                    existing.update(row_updates)
                    bucket_overrides[key] = existing
                    tracked_rows.add(key)
                st.session_state[aggrid_ver_key] = aggrid_version + 1
                st.session_state.pop("consolidation_run", None)
                st.rerun()

            selected_targets = _extract_aggrid_selected_targets(
                grid_response.get("selected_rows")
            )
        else:
            btn_col1, btn_col2 = st.columns(2)
            if btn_col1.button(
                "Select All Shown",
                key=f"bucket-btn-select-all-{upload_key}",
            ):
                st.session_state[select_all_key] = True
                st.session_state.pop(editor_key, None)
            if btn_col2.button(
                "Clear Selection",
                key=f"bucket-btn-clear-sel-{upload_key}",
            ):
                st.session_state[select_all_key] = False
                st.session_state.pop(editor_key, None)

            default_selected = bool(st.session_state.get(select_all_key, False))
            editor_df = pd.DataFrame(
                [{"Select": default_selected, **row} for row in visible_issue_rows],
                columns=["Select", *_BUCKET_ISSUE_DISPLAY_COLUMNS],
            )
            edited_df = st.data_editor(
                editor_df,
                hide_index=True,
                width="stretch",
                disabled=list(_BUCKET_READ_ONLY_COLUMNS),
                column_config={
                    "Select": st.column_config.CheckboxColumn("Select", default=False),
                    "Final Bucket": st.column_config.SelectboxColumn(
                        "Final Bucket",
                        options=list(allowed_buckets.keys()),
                    ),
                    "Bucket - 2": st.column_config.SelectboxColumn(
                        "Bucket - 2",
                        options=all_sub_buckets,
                    ),
                },
                key=editor_key,
            )

            pending_inline_updates = []
            for idx in range(len(edited_df)):
                orig_row = editor_df.iloc[idx]
                new_row = edited_df.iloc[idx]
                row_updates = {}
                for col in MANDATORY_COLUMNS:
                    if str(new_row[col]) != str(orig_row[col]):
                        val = new_row[col]
                        row_updates[col] = "" if val == "—" else val
                if row_updates:
                    excel_row = _coerce_excel_row(new_row["Excel row number"])
                    if excel_row is None:
                        continue
                    key = (str(new_row["Source filename"]).strip(), excel_row)
                    pending_inline_updates.append((key, row_updates))
            if pending_inline_updates:
                _push_bucket_undo_snapshot(undo_stack, bucket_overrides)
                for key, row_updates in pending_inline_updates:
                    existing = dict(bucket_overrides.get(key, {}))
                    existing.update(row_updates)
                    bucket_overrides[key] = existing
                    tracked_rows.add(key)
                st.session_state.pop(editor_key, None)
                st.session_state.pop("consolidation_run", None)
                st.rerun()

            selected_mask = (
                edited_df["Select"].fillna(False).astype(bool)
                if not edited_df.empty and "Select" in edited_df.columns
                else pd.Series(dtype=bool)
            )
            selected_targets = [
                (
                    str(edited_df.loc[row_idx, "Source filename"]),
                    int(edited_df.loc[row_idx, "Excel row number"]),
                )
                for row_idx in edited_df.index[selected_mask]
            ]

        selected_count = len(selected_targets)
        st.markdown("**Bulk Update Selected Rows**")
        st.caption(f"Selected rows: **{selected_count}** (of {len(all_issue_rows)} total)")
        bulk_c1, bulk_c2, bulk_c3 = st.columns(3)
        final_bucket_options = list(allowed_buckets.keys())
        new_final_bucket = bulk_c1.selectbox(
            "New Final Bucket",
            options=final_bucket_options,
            key=f"bulk-final-bucket-{upload_key}",
        )
        sub_bucket_options = list(allowed_buckets.get(new_final_bucket, ()))
        new_bucket_2 = bulk_c2.selectbox(
            "New Bucket - 2",
            options=sub_bucket_options,
            key=f"bulk-sub-bucket-{upload_key}-{new_final_bucket}",
        )
        new_rca = bulk_c3.text_input(
            "New RCA (optional)",
            value="",
            key=f"bulk-rca-{upload_key}",
            help="Leave blank to preserve each row's existing RCA.",
        )

        act_c1, act_c2 = st.columns(2)
        if act_c1.button(
            "Apply to Selected Rows",
            disabled=selected_count == 0,
            key=f"bucket-apply-bulk-{upload_key}",
        ):
            _push_bucket_undo_snapshot(undo_stack, bucket_overrides)
            for key in selected_targets:
                update_payload: dict[str, object] = {
                    "Final Bucket": new_final_bucket,
                    "Bucket - 2": new_bucket_2,
                }
                if new_rca.strip():
                    update_payload["RCA"] = new_rca.strip()
                existing = dict(bucket_overrides.get(key, {}))
                existing.update(update_payload)
                bucket_overrides[key] = existing
                tracked_rows.add(key)
            st.session_state[aggrid_ver_key] = aggrid_version + 1
            st.session_state[select_all_key] = False
            st.session_state.pop(editor_key, None)
            st.session_state.pop("consolidation_run", None)
            st.rerun()

        if act_c2.button(
            "Reset Manual Bucket Edits",
            disabled=not bucket_overrides,
            key=f"bucket-reset-edits-{upload_key}",
        ):
            bucket_overrides.clear()
            tracked_rows.clear()
            undo_stack.clear()
            st.session_state[hide_resolved_key] = False
            st.session_state[aggrid_ver_key] = aggrid_version + 1
            st.session_state[select_all_key] = False
            st.session_state.pop(editor_key, None)
            st.session_state.pop("consolidation_run", None)
            st.rerun()
    elif available_results and bucket_overrides:
        if st.button(
            "Reset Manual Bucket Edits",
            key=f"bucket-reset-edits-valid-{upload_key}",
        ):
            bucket_overrides.clear()
            tracked_rows.clear()
            st.session_state.pop(f"bucket-select-all-{upload_key}", None)
            st.session_state.pop(f"bucket-editor-{upload_key}", None)
            st.session_state.pop("consolidation_run", None)
            st.rerun()
    elif not available_results:
        st.info("Bucket validation could not run for the uploaded workbooks.")
    _render_update_download_controls(
        prepared_files,
        uploaded_bytes_by_name,
        bucket_overrides,
        om_start_overrides,
        upload_key,
    )
    st.caption(
        "Bucket values are compared case-insensitively after trimming outer "
        "spaces. Original values are preserved; mismatches are not corrected."
    )


def _render_validation_report(
    batch: PreparedBatchResult,
    decision_keys: list[str],
    decisions: dict[str, dict[str, Any]],
    header_keys: list[str],
    manual_header_rows: dict[str, int],
    header_review_candidates: dict[str, tuple[int, ...]],
) -> None:
    st.subheader("Per-file validation report")
    summary_rows = []
    for prepared_file in batch.files:
        project_result = _project_result(prepared_file)
        row_count = (
            len(prepared_file.source_dataframe)
            if prepared_file.source_dataframe is not None
            else None
        )
        summary_rows.append(
            {
                "Filename": prepared_file.filename,
                "Rows": row_count if row_count is not None else "Unavailable",
                "Excel header row": (
                    prepared_file.header_row
                    if prepared_file.header_row is not None
                    else "Manual review" if prepared_file.header_candidates
                    else "Not detected" if prepared_file.error
                    == "Header not detected within the first 5 rows."
                    else "Unavailable"
                ),
                "Status": _overall_status(prepared_file, project_result),
            }
        )
    st.dataframe(summary_rows, hide_index=True, width="stretch")
    for prepared_file, decision_key, header_key in zip(
        batch.files,
        decision_keys,
        header_keys,
        strict=True,
    ):
        _render_prepared_file(
            prepared_file,
            decision_key,
            decisions,
            header_key,
            manual_header_rows,
            header_review_candidates,
        )

    st.caption(
        "Validation reads only the RCA_Data worksheet. Suggested column mappings "
        "are not approved. Recognized 4G Project variants are normalized "
        "automatically in memory; other Project corrections require explicit "
        "approval."
    )


def _render_duplicate_review(
    groups: tuple[DuplicateReviewGroup, ...],
    duplicate_rows_detected: int,
    decisions: dict[str, str],
    upload_key: str,
) -> bool:
    st.subheader("Exact Duplicate Review")
    st.write(
        f"**Duplicate groups:** {len(groups)}  \n"
        f"**Duplicate rows detected:** {duplicate_rows_detected}"
    )
    st.caption(
        "The full uploaded batch is checked across all dates after O&M Start = "
        "Yes and Outage Min. > 0 filtering. Date remains part of the exact "
        "12-column duplicate key."
    )
    if not groups:
        st.info("No exact duplicate rows found across the eligible full dataset.")
        return True

    remove_all_column, keep_all_column = st.columns(2)
    if remove_all_column.button(
        "Approve & Remove All Duplicates",
        key=f"duplicate-remove-all-{upload_key}",
    ):
        decisions.update({group.group_id: "remove" for group in groups})
        st.session_state.pop("consolidation_run", None)
    if keep_all_column.button(
        "Keep All Duplicates",
        key=f"duplicate-keep-all-{upload_key}",
    ):
        decisions.update({group.group_id: "keep" for group in groups})
        st.session_state.pop("consolidation_run", None)
    if any(
        decisions.get(group.group_id) in ("remove", "keep")
        for group in groups
    ) and st.button(
        "Reset Duplicate Decision",
        key=f"duplicate-reset-{upload_key}",
    ):
        decisions.clear()
        st.session_state.pop("consolidation_run", None)

    for group in groups:
        table_rows = []
        for occurrence in group.occurrences:
            row = {
                "Duplicate Group": group.group_id,
                "Role": occurrence.role,
                "Occurrence": occurrence.occurrence_label,
                "Source filename": occurrence.provenance.filename,
                "Original Excel row number": (
                    occurrence.provenance.excel_row_number
                ),
            }
            row.update(
                zip(MANDATORY_COLUMNS, occurrence.values, strict=True)
            )
            table_rows.append(row)
        with st.expander(
            f"{group.group_id} — {len(group.occurrences) - 1} duplicate row(s)",
            expanded=True,
        ):
            st.dataframe(
                pd.DataFrame(table_rows),
                hide_index=True,
                width="stretch",
            )
        decision = decisions.get(group.group_id)
        if decision == "remove":
            st.success("Decision recorded: remove subsequent duplicate row(s).")
        elif decision == "keep":
            st.success("Decision recorded: keep all rows in this group.")

    unresolved_groups = [
        group.group_id
        for group in groups
        if decisions.get(group.group_id) not in ("remove", "keep")
    ]
    if unresolved_groups:
        st.warning(
            "Choose whether to remove or keep every duplicate group before "
            "starting consolidation. Unresolved groups: "
            + ", ".join(unresolved_groups)
            + "."
        )
        return False
    return True


def _render_master_reference_section() -> MasterReferenceBaseline | None:
    st.subheader("Step 1 — Master Site / Project Reference Workbook")
    st.markdown(
        '<p class="section-note">Upload your latest master site workbook '
        "(for example, 4G_LWE_Data_project.xlsx) to dynamically derive active "
        "(Project, Circle) pairs and O&M Start = Yes site counts.</p>",
        unsafe_allow_html=True,
    )
    uploader_nonce = st.session_state.get("master_ref_uploader_nonce", 0)
    master_upload = st.file_uploader(
        "Master Site / Project Reference Workbook",
        type=["xlsx", "xlsm"],
        key=f"master-reference-uploader-{uploader_nonce}",
        help="Optional for consolidation, required for Missing Date & Circle Coverage Summary.",
    )
    if master_upload is not None:
        master_sig = (
            master_upload.name,
            hashlib.sha256(master_upload.getvalue()).hexdigest(),
        )
        if st.session_state.get("master_reference_signature") != master_sig:
            try:
                baseline = read_master_reference(
                    master_upload,
                    filename=master_upload.name,
                )
                st.session_state["master_reference_baseline"] = baseline
                st.session_state["master_reference_signature"] = master_sig
                st.session_state.pop("master_reference_error", None)
            except (MasterReferenceError, ExcelReadError, ValueError) as exc:
                st.session_state.pop("master_reference_baseline", None)
                st.session_state["master_reference_signature"] = master_sig
                st.session_state["master_reference_error"] = str(exc)

    master_error = st.session_state.get("master_reference_error")
    if master_error:
        st.error(master_error)

    baseline = st.session_state.get("master_reference_baseline")
    if baseline is not None:
        if st.button("Clear Master Reference", key="clear-master-reference"):
            st.session_state.pop("master_reference_baseline", None)
            st.session_state.pop("master_reference_signature", None)
            st.session_state.pop("master_reference_error", None)
            st.session_state["master_ref_uploader_nonce"] = uploader_nonce + 1
            st.rerun()

        col_4g, col_lwe, col_pairs, col_sites = st.columns(4)
        col_4g.metric(
            "Active 4G Satu Circles",
            len(baseline.active_4g_circles),
            f"{sum(baseline.active_4g_circles.values())} O&M Yes sites",
        )
        col_lwe.metric(
            "Active LWE Circles",
            len(baseline.active_lwe_circles),
            f"{sum(baseline.active_lwe_circles.values())} O&M Yes sites",
        )
        col_pairs.metric("Active (Project, Circle) Pairs", len(baseline.active_pairs))
        col_sites.metric("Total Active Sites", baseline.total_active_sites)
        st.caption(
            f"Loaded `{baseline.filename}` (sheet `{baseline.sheet_name}`, "
            f"O&M column `{baseline.om_start_column}`)."
        )
        baseline_rows = [
            {
                "Project": pair.project,
                "Circle": pair.circle,
                "Total Sites": pair.total_sites,
                "O&M Start = Yes Sites": pair.active_sites,
            }
            for pair in baseline.active_pairs
        ]
        st.dataframe(baseline_rows, hide_index=True, width="stretch")
    return baseline


def _render_coverage_summary_section(
    corrected_batch: PreparedBatchResult,
    baseline: MasterReferenceBaseline | None,
    upload_key: str,
) -> CoverageSummaryResult | None:
    if baseline is None:
        return None
    coverage_df = extract_coverage_dataset(corrected_batch)
    if coverage_df.empty:
        return None

    st.subheader("Step 2 — Missing Date & Circle Coverage Summary")
    bounds = get_valid_date_bounds(coverage_df)
    if bounds is None:
        st.info("No valid Date values were found in the uploaded RCA dataset.")
        return None

    min_date, max_date = bounds
    range_key = f"{upload_key}-{baseline.filename}-{baseline.om_start_column}"
    start_col, end_col = st.columns(2)
    start_date = start_col.date_input(
        "Coverage Start Date",
        value=min_date,
        key=f"coverage-start-{range_key}",
    )
    end_date = end_col.date_input(
        "Coverage End Date",
        value=max_date,
        key=f"coverage-end-{range_key}",
    )
    if start_date is None or end_date is None:
        st.info("Select both Start Date and End Date to view coverage.")
        return None
    if start_date > end_date:
        st.error("Coverage Start Date must be on or before Coverage End Date.")
        return None

    summary = build_coverage_summary(coverage_df, baseline, start_date, end_date)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Days in Range", summary.total_days)
    m2.metric("Complete Days", summary.complete_days)
    m3.metric("Partially Missing Days", summary.partial_days)
    m4.metric("Completely Missing Days", summary.completely_missing_days)

    if summary.completely_missing_dates:
        missing_str = ", ".join(d.isoformat() for d in summary.completely_missing_dates)
        st.warning(f"**Completely Missing Dates:** {missing_str}")
    else:
        st.success("No completely missing dates in the selected range.")

    st.markdown("**Date-wise Missing Circle Table**")
    date_table = [
        {
            "Date": row.date.isoformat(),
            "Status": row.status,
            "Missing 4G Satu Circles": ", ".join(row.missing_4g_satu_circles) or "None",
            "Missing LWE Circles": ", ".join(row.missing_lwe_circles) or "None",
            "Submitted Records": row.submitted_records,
        }
        for row in summary.date_rows
    ]
    st.dataframe(date_table, hide_index=True, width="stretch")

    st.markdown("**Circle-wise Coverage & Missing Dates Table**")
    circle_table = [
        {
            "Project": row.project,
            "Circle": row.circle,
            "O&M Start = Yes Sites": row.om_start_yes_sites,
            "Present Days": row.present_days,
            "Missing Days": row.missing_days,
            "Missing Dates": ", ".join(d.isoformat() for d in row.missing_dates) or "None",
        }
        for row in summary.circle_rows
    ]
    st.dataframe(circle_table, hide_index=True, width="stretch")
    return summary


def _render_om_start_verification(
    corrected_batch: PreparedBatchResult,
    baseline: MasterReferenceBaseline | None,
    om_start_overrides: dict[tuple[str, int], str],
    upload_key: str,
) -> None:
    if baseline is None:
        return
    st.subheader("O&M Start Master Verification")
    if not baseline.has_site_id_column or not baseline.site_om_status:
        st.info(
            "The uploaded Master Reference Workbook does not contain a "
            "Site ID (`btsIpId` / `Site ID`) column for per-site O&M Start "
            "cross-verification."
        )
        return

    file_results: list[OmStartFileVerificationResult] = []
    all_findings: list[OmStartFinding] = []
    for pf in corrected_batch.files:
        if pf.classified_dataframe is None:
            continue
        res = verify_om_start_against_master(
            pf.classified_dataframe,
            baseline.site_om_status,
            source_filename=pf.filename,
            header_row=pf.header_row or 1,
        )
        file_results.append(res)
        all_findings.extend(res.findings)

    if not file_results:
        return

    total_checked = sum(r.total_rows for r in file_results)
    matched_yes = sum(r.matched_yes for r in file_results)
    matched_no = sum(r.matched_no for r in file_results)
    mismatch_master_yes = sum(r.mismatch_master_yes for r in file_results)
    mismatch_master_no = sum(r.mismatch_master_no for r in file_results)
    not_in_master = sum(r.not_in_master for r in file_results)
    total_mismatches = mismatch_master_yes + mismatch_master_no

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Checked", f"{total_checked:,}")
    c2.metric("Matched — Active (Yes)", f"{matched_yes:,}")
    if matched_no > 0:
        c3.markdown(
            f"""
            <div style="padding: 0.25rem 0;">
                <div style="font-size: 0.875rem; color: inherit; margin-bottom: 0.25rem;">
                    Matched — Inactive (No)
                </div>
                <div style="font-size: 2.25rem; font-weight: 700; color: #dc2626; line-height: 1.2;">
                    {matched_no:,}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        c3.metric("Matched — Inactive (No)", f"{matched_no:,}")
    c4.metric("Mismatches", f"{total_mismatches:,}")
    c5.metric("Not in Master", f"{not_in_master:,}")

    matched_no_rows_detail: list[dict[str, object]] = []
    matched_no_site_ids: set[str] = set()
    if matched_no > 0:
        for pf in corrected_batch.files:
            df = pf.classified_dataframe
            if df is None:
                continue
            header_row = pf.header_row or 1
            site_col = df["Site ID"].tolist() if "Site ID" in df.columns else [None] * len(df)
            om_col = df[OM_START_COLUMN].tolist() if OM_START_COLUMN in df.columns else [None] * len(df)
            date_col = df["Date"].tolist() if "Date" in df.columns else [None] * len(df)
            name_col = df["Site Name"].tolist() if "Site Name" in df.columns else [None] * len(df)
            circle_col = df["Circle"].tolist() if "Circle" in df.columns else [None] * len(df)
            for row_pos, (raw_site, raw_om, raw_date, raw_name, raw_circle) in enumerate(
                zip(site_col, om_col, date_col, name_col, circle_col, strict=True)
            ):
                norm_site = normalize_site_id(raw_site)
                if norm_site is None or norm_site not in baseline.site_om_status:
                    continue
                master_om = normalize_om_start(baseline.site_om_status[norm_site])
                uploaded_om = normalize_om_start(raw_om)
                if master_om != "Yes" and not (master_om == "No" and uploaded_om == "Yes"):
                    matched_no_site_ids.add(norm_site)
                    matched_no_rows_detail.append(
                        {
                            "Source filename": pf.filename,
                            "Excel row number": header_row + row_pos + 1,
                            "Date": _format_bucket_issue_value(raw_date, "Date"),
                            "Site ID": _format_bucket_issue_value(raw_site, "Site ID"),
                            "Site Name": _format_bucket_issue_value(raw_name, "Site Name"),
                            "Circle": _format_bucket_issue_value(raw_circle, "Circle"),
                            "Uploaded O&M Start": uploaded_om or "—",
                            "Master O&M Start": master_om or "—",
                        }
                    )

        matched_no_sites = len(matched_no_site_ids) or matched_no
        st.warning(
            f"⚠️ **Note:** **{matched_no_sites:,} site(s) ({matched_no:,} row(s))** "
            "are NOT marked `O&M Start = Yes` in your Master sheet, even though they "
            "are present in your uploaded consolidation data "
            "*(these rows will be excluded during consolidation)*."
        )
        if matched_no_rows_detail:
            with st.expander(
                f"View Inactive (No) sites ({matched_no:,} row(s))",
                expanded=False,
            ):
                st.dataframe(
                    pd.DataFrame(matched_no_rows_detail),
                    hide_index=True,
                    width="stretch",
                )

    summary_rows = [
        {
            "Filename": r.filename,
            "Rows Checked": r.total_rows,
            "Matched — Active (Yes)": r.matched_yes,
            "Matched — Inactive (No)": r.matched_no,
            "Mismatches": r.mismatch_master_yes + r.mismatch_master_no,
            "Not in Master": r.not_in_master,
        }
        for r in file_results
    ]

    if total_mismatches == 0 and not_in_master == 0:
        if matched_no > 0:
            st.success(
                f"✅ No Master vs. File discrepancies found "
                f"({matched_yes:,} Active / Yes rows ready; "
                f"{matched_no:,} Inactive / No rows will be excluded)."
            )
        else:
            st.success(
                f"✅ No Master vs. File discrepancies found "
                f"({matched_yes:,} Active / Yes rows ready)."
            )
        with st.expander("View per-file breakdown", expanded=False):
            st.dataframe(summary_rows, hide_index=True, width="stretch")
        if om_start_overrides and st.button(
            "Reset Sync",
            key=f"om-reset-overrides-{upload_key}",
        ):
            om_start_overrides.clear()
            st.session_state.pop("consolidation_run", None)
            st.rerun()
        return

    def _site_and_row_counts(status_key: str) -> tuple[int, int]:
        matching = [f for f in all_findings if f.verification_status == status_key]
        distinct_sites = {
            normalize_site_id(f.site_id) or f"{f.source_filename}:{f.excel_row_number}"
            for f in matching
        }
        return len(distinct_sites), len(matching)

    if mismatch_master_no > 0:
        s_cnt, r_cnt = _site_and_row_counts(STATUS_MISMATCH_MASTER_NO)
        st.warning(
            f"⚠️ **{s_cnt:,} site(s) ({r_cnt:,} row(s))** are **NOT in O&M Start (No)** "
            "in your Master sheet, but marked **Yes** in your uploaded consolidation data "
            "*(these will be included unless synced with Master)*."
        )
    if mismatch_master_yes > 0:
        s_cnt, r_cnt = _site_and_row_counts(STATUS_MISMATCH_MASTER_YES)
        st.warning(
            f"⚠️ **{s_cnt:,} site(s) ({r_cnt:,} row(s))** **ARE in O&M Start (Yes)** "
            "in your Master sheet, but marked **No/Blank** in your uploaded consolidation data "
            "*(these will be skipped unless synced with Master)*."
        )
    if not_in_master > 0:
        s_cnt, r_cnt = _site_and_row_counts(STATUS_NOT_IN_MASTER)
        st.info(
            f"❓ **{s_cnt:,} site(s) ({r_cnt:,} row(s))** in your uploaded data "
            "were not found in your Master sheet."
        )

    st.dataframe(summary_rows, hide_index=True, width="stretch")

    readable_status_labels = {
        STATUS_MISMATCH_MASTER_NO: "No in Master, Yes in File",
        STATUS_MISMATCH_MASTER_YES: "Yes in Master, No/Blank in File",
        STATUS_NOT_IN_MASTER: "Not in Master",
    }
    finding_rows = [
        {
            "Source filename": f.source_filename,
            "Excel row number": f.excel_row_number,
            "Date": _format_bucket_issue_value(f.date_value, "Date"),
            "Site ID": _format_bucket_issue_value(f.site_id, "Site ID"),
            "Site Name": _format_bucket_issue_value(f.site_name, "Site Name"),
            "Circle": _format_bucket_issue_value(f.circle, "Circle"),
            "Uploaded O&M Start": f.uploaded_om_start,
            "Master O&M Start": f.master_om_start,
            "Verification Status": readable_status_labels.get(
                f.verification_status,
                f.verification_status,
            ),
        }
        for f in all_findings
    ]
    findings_df = pd.DataFrame(finding_rows)
    if _HAS_AGGRID:
        gb = GridOptionsBuilder.from_dataframe(findings_df)
        gb.configure_default_column(
            filter=_excel_checklist_filter_jscode(),
            sortable=True,
            resizable=True,
            editable=False,
        )
        gb.configure_grid_options(
            enableCellTextSelection=True,
            ensureDomOrder=True,
        )
        AgGrid(
            findings_df,
            gridOptions=gb.build(),
            fit_columns_on_grid_load=False,
            allow_unsafe_jscode=True,
            key=f"om-verify-aggrid-{upload_key}-{len(om_start_overrides)}",
        )
    else:
        st.dataframe(findings_df, hide_index=True, width="stretch")

    if total_mismatches > 0 or om_start_overrides:
        btn_c1, btn_c2 = st.columns(2)
        if total_mismatches > 0 and btn_c1.button(
            "Sync Mismatches with Master Sheet (In-Memory)",
            key=f"om-apply-master-{upload_key}",
        ):
            for finding in all_findings:
                if finding.is_mismatch:
                    om_start_overrides[
                        (finding.source_filename.strip(), finding.excel_row_number)
                    ] = finding.master_om_start
            st.session_state.pop("consolidation_run", None)
            st.rerun()

        if om_start_overrides and btn_c2.button(
            "Reset Sync",
            key=f"om-reset-overrides-{upload_key}",
        ):
            om_start_overrides.clear()
            st.session_state.pop("consolidation_run", None)
            st.rerun()


def _available_reporting_dates(
    corrected_batch: PreparedBatchResult,
) -> tuple[tuple[date, ...], dict[date, int]]:
    coverage_df = extract_coverage_dataset(corrected_batch)
    counts: dict[date, int] = {}
    if "Date" not in coverage_df.columns or coverage_df.empty:
        return (), counts
    for raw_value in coverage_df["Date"].tolist():
        parsed = _parse_calendar_date(raw_value)
        if parsed is not None:
            counts[parsed] = counts.get(parsed, 0) + 1
    return tuple(sorted(counts)), counts


def _render_consolidation_result(
    result: ConsolidationResult,
    *,
    coverage_summary: CoverageSummaryResult | None = None,
) -> None:
    st.subheader("Consolidated RCA_Data")
    st.write(f"**Reporting Date:** {result.filter_audit.reporting_date.isoformat()}")
    st.write(f"**Batch status:** {result.status.value}")
    st.write(
        f"**Full-dataset duplicate records detected:** "
        f"{result.duplicates_detected}"
    )
    st.write(
        f"**Full-dataset duplicate records removed:** "
        f"{result.duplicates_removed}"
    )
    st.write(
        f"**Full-dataset duplicate records kept:** {result.duplicates_kept}"
    )
    st.write(
        f"**Final records for selected reporting date:** {len(result.dataframe)}"
    )
    st.subheader("Above 98.5 – Automatic Classification Summary")
    above_threshold = getattr(result, "above_threshold_audit", None)
    if above_threshold is None:
        file_audits = tuple(
            getattr(file_result, "above_threshold_audit", None)
            for file_result in result.file_results
            if getattr(file_result, "above_threshold_audit", None) is not None
        )
        if file_audits:
            above_threshold = aggregate_above_threshold_audits(file_audits)
    if above_threshold is None:
        st.warning(
            "Above 98.5 classification audit is unavailable for this consolidation "
            "result. Rerun consolidation to generate a fresh audit."
        )
    else:
        st.write(
            {
                "Records containing Above 98.5": (
                    above_threshold.records_containing_above_985
                ),
                "Records automatically converted": (
                    above_threshold.successfully_classified_records
                ),
                "Not converted because classification fields were populated": (
                    above_threshold.not_classified_populated_fields
                ),
                "Records not eligible for conversion": (
                    above_threshold.not_eligible_records
                ),
            }
        )
        if above_threshold.successfully_classified_records > 0:
            st.success(
                f"{above_threshold.successfully_classified_records} records "
                "were automatically classified because their Up Time Bucket "
                "contained Above 98.5. Final Bucket was assigned BSNL Media, "
                "while Bucket - 2 and RCA were assigned Fluctuation."
            )
        else:
            st.info("No records were automatically converted.")

        st.markdown(
            "**Reason:** `Up Time Bucket = Above 98.5` or "
            "`Above 98.5%` and all three classification fields were blank."
        )
        st.table(
            pd.DataFrame(
                [
                    {
                        "Column": "Final Bucket",
                        "Original value": "Blank",
                        "Updated value": "BSNL Media",
                    },
                    {
                        "Column": "Bucket - 2",
                        "Original value": "Blank",
                        "Updated value": "Fluctuation",
                    },
                    {
                        "Column": "RCA",
                        "Original value": "Blank",
                        "Updated value": "Fluctuation",
                    },
                ]
            )
        )
    per_file_classification = []
    for file_result in result.file_results:
        audit = getattr(file_result, "above_threshold_audit", None)
        per_file_classification.append(
            {
                "Filename": file_result.filename,
                "Extra columns containing Above 98.5": (
                    ", ".join(
                        str(column)
                        for column in audit.extra_columns_containing_category
                    )
                    if audit is not None
                    else "Unavailable"
                ),
                "Records containing Above 98.5": (
                    audit.records_containing_above_985
                    if audit is not None
                    else "Unavailable"
                ),
                "Eligible": audit.eligible_records if audit is not None else "Unavailable",
                "Successfully auto-classified": (
                    audit.successfully_classified_records
                    if audit is not None
                    else "Unavailable"
                ),
                "Not auto-classified": (
                    audit.not_classified_populated_fields
                    if audit is not None
                    else "Unavailable"
                ),
                "Not eligible": (
                    audit.not_eligible_records
                    if audit is not None
                    else "Unavailable"
                ),
            }
        )
    st.dataframe(per_file_classification, hide_index=True, width="stretch")
    if above_threshold is not None:
        conversion_rows = []
        conversion_events = getattr(above_threshold, "conversion_events", None)
        if conversion_events is None:
            st.warning(
                "Detailed conversion events are unavailable for this audit result."
            )
            conversion_events = ()
        for event in conversion_events:
            conversion_rows.append(
                {
                    "Source filename": event.source_filename,
                    "Original Excel row number": event.excel_row_number,
                    "Up Time Bucket value": event.trigger_value,
                    "Previous Final Bucket": (
                        event.previous_final_bucket
                        if not pd.isna(event.previous_final_bucket)
                        else "Blank"
                    ),
                    "Previous Bucket - 2": (
                        event.previous_bucket_2
                        if not pd.isna(event.previous_bucket_2)
                        else "Blank"
                    ),
                    "Previous RCA": (
                        event.previous_rca
                        if not pd.isna(event.previous_rca)
                        else "Blank"
                    ),
                    "Updated Final Bucket": event.updated_final_bucket,
                    "Updated Bucket - 2": event.updated_bucket_2,
                    "Updated RCA": event.updated_rca,
                    "Reason for automatic classification": event.reason,
                }
            )
        with st.expander("Detailed Above 98.5 conversion audit"):
            if conversion_rows:
                st.dataframe(
                    pd.DataFrame(conversion_rows),
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.info("No records were actually modified.")
    st.subheader("Record filtering audit")
    audit = result.filter_audit
    st.write(f"**Reporting date:** {audit.reporting_date.isoformat()}")
    st.write(
        {
            "Original records read": audit.original_records,
            "Records matching reporting date": (
                audit.records_matching_reporting_date
            ),
            "Records remaining after O&M filter": audit.records_after_om_filter,
            "Records remaining after outage filter": (
                audit.records_after_outage_filter
            ),
            "Excluded by reporting-date filter": (
                audit.excluded_by_reporting_date
            ),
            "Excluded by O&M filter": audit.excluded_by_om_filter,
            "Excluded by outage-minutes filter": (
                audit.excluded_by_outage_filter
            ),
            "Final selected-date records": (
                audit.records_after_duplicate_removal
            ),
            "Full-dataset duplicate rows detected": audit.duplicates_detected,
            "Full-dataset duplicate rows removed": audit.duplicates_removed,
            "Full-dataset duplicate rows kept": audit.duplicates_kept,
            "Blank Date values": audit.blank_date_values,
            "Invalid Date values": audit.invalid_date_values,
            "Blank O&M Start values": audit.blank_om_values,
            "Invalid O&M Start values": audit.invalid_om_values,
            "Blank Outage Min. values": audit.blank_outage_values,
            "Invalid Outage Min. values": audit.invalid_outage_values,
        }
    )
    per_file_audits = []
    for file_result in result.file_results:
        file_audit = file_result.filter_audit
        if file_audit is None:
            per_file_audits.append(
                {
                    "Filename": file_result.filename,
                    "Filter audit": "Unavailable",
                }
            )
            continue
        per_file_audits.append(
            {
                "Filename": file_result.filename,
                "Original records read": file_audit.original_records,
                "Matching reporting date": (
                    file_audit.records_matching_reporting_date
                ),
                "After O&M filter": file_audit.records_after_om_filter,
                "After outage filter": file_audit.records_after_outage_filter,
                "Excluded by date": file_audit.excluded_by_reporting_date,
                "Excluded by O&M": file_audit.excluded_by_om_filter,
                "Excluded by outage": file_audit.excluded_by_outage_filter,
                "Final selected-date records": (
                    file_audit.records_after_duplicate_removal
                ),
                "Full-dataset duplicate rows detected": (
                    file_audit.duplicates_detected
                ),
                "Full-dataset duplicate rows removed": (
                    file_audit.duplicates_removed
                ),
                "Full-dataset duplicate rows kept": (
                    file_audit.duplicates_kept
                ),
                "Blank Date": file_audit.blank_date_values,
                "Invalid Date": file_audit.invalid_date_values,
                "Blank O&M Start": file_audit.blank_om_values,
                "Invalid O&M Start": file_audit.invalid_om_values,
                "Blank Outage Min.": file_audit.blank_outage_values,
                "Invalid Outage Min.": file_audit.invalid_outage_values,
            }
        )
    st.dataframe(per_file_audits, hide_index=True, width="stretch")
    st.caption(
        "Date findings cover all input rows; O&M findings cover rows matching "
        "the selected date; outage findings cover rows retained by the O&M filter."
    )
    if result.dataframe.empty:
        st.info(
            "No records matched the selected reporting date and all required "
            "record filters."
        )
    else:
        st.dataframe(result.dataframe, hide_index=True, width="stretch")
    st.download_button(
        "Download consolidated Excel workbook",
        data=write_rca_workbook(
            result.dataframe,
            coverage_summary=coverage_summary,
        ),
        file_name="RCA_Consolidated.xlsx",
        mime=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
        width="stretch",
    )
    for file_result in result.file_results:
        if file_result.error:
            st.error(f"{file_result.filename}: {file_result.error}")

st.set_page_config(
    page_title="RCA Data Consolidation System",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp {
        background: #f4f7fb;
    }
    .block-container {
        max-width: 1180px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }
    section[data-testid="stSidebar"] {
        background: #10233f;
    }
    section[data-testid="stSidebar"] * {
        color: #eef4ff;
    }
    .brand-mark {
        color: #91c8ff;
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
    }
    .sidebar-app-name {
        font-size: 1.15rem;
        font-weight: 700;
        line-height: 1.35;
        margin: 0.35rem 0 1.75rem;
    }
    .nav-heading {
        color: #91a6c3 !important;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.1em;
        margin-bottom: 0.6rem;
        text-transform: uppercase;
    }
    .nav-item {
        border-radius: 0.5rem;
        color: #d6e1f0 !important;
        display: block;
        margin: 0.25rem 0;
        padding: 0.65rem 0.8rem;
    }
    .nav-item.active {
        background: #1c3d66;
        color: #ffffff !important;
        font-weight: 700;
    }
    section[data-testid="stSidebar"] button[kind="secondary"],
    section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] {
        background-color: rgba(255, 255, 255, 0.10) !important;
        color: #ffffff !important;
        border: 1px solid rgba(255, 255, 255, 0.22) !important;
    }
    section[data-testid="stSidebar"] button[kind="secondary"]:hover,
    section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover {
        background-color: rgba(255, 255, 255, 0.20) !important;
        color: #ffffff !important;
        border-color: rgba(255, 255, 255, 0.38) !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"],
    section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
        background-color: #2563eb !important;
        border: 1px solid #3b82f6 !important;
        color: #ffffff !important;
        font-weight: 700 !important;
    }
    section[data-testid="stSidebar"] button[kind="primary"]:hover,
    section[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
        background-color: #1d4ed8 !important;
        color: #ffffff !important;
    }
    section[data-testid="stSidebar"] button p,
    section[data-testid="stSidebar"] button span,
    section[data-testid="stSidebar"] button div {
        color: #ffffff !important;
    }
    .main button[kind="secondary"],
    section[data-testid="stMain"] button[kind="secondary"],
    section[data-testid="stMain"] button[data-testid="stBaseButton-secondary"] {
        background-color: #f8fafc !important;
        color: #0f172a !important;
        border: 1px solid #cbd5e1 !important;
    }
    .main button[kind="secondary"]:hover,
    section[data-testid="stMain"] button[kind="secondary"]:hover,
    section[data-testid="stMain"] button[data-testid="stBaseButton-secondary"]:hover {
        background-color: #e2e8f0 !important;
        color: #0f172a !important;
    }
    .main button[kind="secondary"] p,
    .main button[kind="secondary"] span,
    .main button[kind="secondary"] div,
    section[data-testid="stMain"] button[kind="secondary"] p,
    section[data-testid="stMain"] button[kind="secondary"] span,
    section[data-testid="stMain"] button[kind="secondary"] div,
    section[data-testid="stMain"] button[data-testid="stBaseButton-secondary"] p,
    section[data-testid="stMain"] button[data-testid="stBaseButton-secondary"] span,
    section[data-testid="stMain"] button[data-testid="stBaseButton-secondary"] div {
        color: #0f172a !important;
    }
    .main button[kind="primary"],
    section[data-testid="stMain"] button[kind="primary"],
    section[data-testid="stMain"] button[data-testid="stBaseButton-primary"] {
        background-color: #1d5680 !important;
        color: #ffffff !important;
        border: 1px solid #1d5680 !important;
        font-weight: 600 !important;
    }
    .main button[kind="primary"]:hover,
    section[data-testid="stMain"] button[kind="primary"]:hover,
    section[data-testid="stMain"] button[data-testid="stBaseButton-primary"]:hover {
        background-color: #12345a !important;
        color: #ffffff !important;
    }
    .main button[kind="primary"] p,
    .main button[kind="primary"] span,
    .main button[kind="primary"] div,
    section[data-testid="stMain"] button[kind="primary"] p,
    section[data-testid="stMain"] button[kind="primary"] span,
    section[data-testid="stMain"] button[kind="primary"] div,
    section[data-testid="stMain"] button[data-testid="stBaseButton-primary"] p,
    section[data-testid="stMain"] button[data-testid="stBaseButton-primary"] span,
    section[data-testid="stMain"] button[data-testid="stBaseButton-primary"] div {
        color: #ffffff !important;
    }
    .hero {
        background: linear-gradient(115deg, #12345a, #1d5680);
        border-radius: 1rem;
        color: #ffffff;
        margin-bottom: 1.5rem;
        padding: 2rem 2.2rem;
    }
    .hero-label {
        color: #b7d9f7;
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
    }
    .hero h1 {
        color: #ffffff;
        font-size: 2.15rem;
        margin: 0.55rem 0;
    }
    .hero p {
        color: #e4effa;
        font-size: 1rem;
        margin: 0;
        max-width: 760px;
    }
    .project-card {
        background: #ffffff;
        border: 1px solid #e1e8f0;
        border-radius: 0.8rem;
        min-height: 108px;
        padding: 1.15rem 1.3rem;
    }
    .project-card h3 {
        color: #17385c;
        font-size: 1.05rem;
        margin: 0 0 0.4rem;
    }
    .project-card p {
        color: #61738a;
        font-size: 0.9rem;
        margin: 0;
    }
    .section-note {
        color: #61738a;
        font-size: 0.9rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown('<div class="brand-mark">RCA WORKSPACE</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sidebar-app-name">RCA Data<br>Consolidation System</div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="nav-heading">Navigation</div>', unsafe_allow_html=True)
    sidebar_nav_container = st.container()
    st.divider()
    st.caption("Workbook validation and consolidation")

st.markdown(
    """
    <div class="hero">
        <div class="hero-label">RCA Data Operations</div>
        <h1>RCA Data Consolidation System</h1>
        <p>
            Bring RCA workbooks together in a consistent master dataset while
            retaining project identity and surfacing data issues for review.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

active_view = st.session_state.setdefault("active_workflow_view", "step1")
nav_container = st.container()
attention_container = st.container()

if active_view in ("step1", "all"):
    st.subheader("Supported projects")
    st.markdown(
        '<p class="section-note">Recognized 4G variants are normalized automatically. '
        "Missing Project values identified from Circle are assigned in memory; other "
        "missing or unsupported values require per-file approval.</p>",
        unsafe_allow_html=True,
    )
    project_columns = st.columns(2)
    with project_columns[0]:
        st.markdown(
            """
            <div class="project-card">
                <h3>LWE</h3>
                <p>Supported project identifier for RCA records.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with project_columns[1]:
        st.markdown(
            """
            <div class="project-card">
                <h3>4G Satu</h3>
                <p>Canonical identifier for 4G Saturation RCA records.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.subheader("Upload workbooks")
    st.markdown(
        '<p class="section-note">Select one or more Excel workbooks to validate the '
        "RCA_Data worksheet. Configure each workbook's header row independently; "
        "changing a row re-runs its validation.</p>",
        unsafe_allow_html=True,
    )
    uploaded_files = st.file_uploader(
        "Excel workbooks",
        type=["xlsx", "xlsm"],
        accept_multiple_files=True,
        help="Supported formats: .xlsx and .xlsm.",
    )
    master_baseline = _render_master_reference_section()
else:
    with st.expander("Step 1: Upload & Setup (Files & Master Reference)", expanded=False):
        uploaded_files = st.file_uploader(
            "Excel workbooks",
            type=["xlsx", "xlsm"],
            accept_multiple_files=True,
            help="Supported formats: .xlsx and .xlsm.",
        )
        master_baseline = _render_master_reference_section()

if uploaded_files:
    upload_signature = _upload_signature(uploaded_files)
    upload_key = hashlib.sha256(repr(upload_signature).encode()).hexdigest()[:16]
    manual_header_rows = st.session_state.setdefault("manual_header_rows", {})
    header_review_candidates = st.session_state.setdefault(
        "header_review_candidates",
        {},
    )
    header_keys = [
        f"{upload_key}-{file_index}"
        for file_index in range(len(uploaded_files))
    ]
    manual_header_signature = tuple(
        (key, manual_header_rows.get(key)) for key in header_keys
    )
    configuration_signature = (upload_signature, manual_header_signature)

    if active_view in ("step1", "all"):
        st.markdown("#### Selected files")
        file_details = [
            {
                "Filename": uploaded_file.name,
                "Size": (
                    f"{uploaded_file.size / (1024 * 1024):.2f} MB"
                    if uploaded_file.size >= 1024 * 1024
                    else f"{uploaded_file.size / 1024:.1f} KB"
                ),
            }
            for uploaded_file in uploaded_files
        ]
        st.dataframe(
            file_details,
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Header rows are detected automatically within the first five rows. "
            "Only ambiguous detections require manual review."
        )
        validate_clicked = st.button(
            "Validate Workbooks",
            type="primary",
            width="stretch",
        )
    else:
        validate_clicked = False

    if (
        st.session_state.get("prepared_signature") != configuration_signature
        or validate_clicked
    ):
        with st.spinner("Reading and validating each workbook..."):
            st.session_state["prepared_batch"] = _prepare_uploaded_files(
                uploaded_files,
                manual_header_rows,
                upload_key,
            )
            st.session_state["prepared_signature"] = configuration_signature
            st.session_state.pop("consolidation_run", None)
            for file_index, prepared_file in enumerate(
                st.session_state["prepared_batch"].files
            ):
                if prepared_file.header_candidates:
                    header_review_candidates[header_keys[file_index]] = (
                        prepared_file.header_candidates
                    )

    prepared_batch = st.session_state.get("prepared_batch")
    if (
        prepared_batch is not None
        and st.session_state.get("prepared_signature") == configuration_signature
    ):
        decisions = st.session_state.setdefault("project_decisions", {})
        bucket_overrides = st.session_state.setdefault(
            "bucket_overrides_by_upload", {}
        ).setdefault(upload_key, {})
        om_start_overrides = st.session_state.setdefault(
            "om_start_overrides_by_upload", {}
        ).setdefault(upload_key, {})
        decision_keys = [
            _project_decision_key(
                upload_key,
                file_index,
                prepared_file.header_row,
            )
            for file_index, prepared_file in enumerate(prepared_batch.files)
        ]
        corrected_files = tuple(
            _with_om_start_overrides(
                _with_bucket_overrides(
                    classify_prepared_file(
                        _with_project_decision(
                            _with_circle_project_assignment(prepared_file),
                            decisions.get(decision_key),
                        )
                    ),
                    bucket_overrides,
                ),
                om_start_overrides,
            )
            for prepared_file, decision_key in zip(
                prepared_batch.files,
                decision_keys,
                strict=True,
            )
        )
        corrected_batch = PreparedBatchResult(files=corrected_files)
        can_consolidate = bool(corrected_files) and all(
            _is_file_ready(prepared_file) for prepared_file in corrected_files
        )

        # Pre-compute live health state for section badges and Attention Required strip
        schema_project_issues = sum(
            0 if _is_file_ready(pf) else 1 for pf in corrected_files
        )
        om_mismatch_count = 0
        if (
            master_baseline is not None
            and master_baseline.has_site_id_column
            and master_baseline.site_om_status
        ):
            for pf in corrected_files:
                if pf.classified_dataframe is not None:
                    om_res = verify_om_start_against_master(
                        pf.classified_dataframe,
                        master_baseline.site_om_status,
                        source_filename=pf.filename,
                        header_row=pf.header_row or 1,
                    )
                    om_mismatch_count += (
                        om_res.mismatch_master_yes + om_res.mismatch_master_no
                    )
        step2_issues = schema_project_issues + om_mismatch_count

        quick_select_key = f"reporting-date-quick-{upload_key}"
        selected_reporting_date = st.session_state.get(quick_select_key)
        bucket_error_count = 0
        if can_consolidate:
            for pf in corrected_files:
                b_res, _ = _bucket_validation_for_file(
                    pf,
                    reporting_date=selected_reporting_date,
                )
                if b_res is not None:
                    bucket_error_count += b_res.invalid_records

        decision_signature = tuple(
            (key, repr(decisions.get(key))) for key in decision_keys
        )
        bucket_overrides_signature = tuple(
            sorted(
                (key, tuple(sorted(updates.items())))
                for key, updates in bucket_overrides.items()
            )
        )
        om_start_overrides_signature = tuple(
            sorted(om_start_overrides.items())
        )
        duplicate_review_context = (
            configuration_signature,
            decision_signature,
            bucket_overrides_signature,
            om_start_overrides_signature,
        )
        if (
            st.session_state.get("duplicate_review_context")
            != duplicate_review_context
        ):
            st.session_state["duplicate_review_context"] = (
                duplicate_review_context
            )
            st.session_state["duplicate_decisions"] = {}
        duplicate_decisions = st.session_state.setdefault(
            "duplicate_decisions",
            {},
        )

        scoped_groups: tuple[DuplicateReviewGroup, ...] = ()
        scoped_dup_rows = 0
        duplicate_review_complete = False
        if can_consolidate and selected_reporting_date is not None:
            duplicate_preview = preview_duplicate_review(corrected_batch)
            scoped_groups = tuple(
                group
                for group in duplicate_preview.duplicate_groups
                if any(
                    _parse_calendar_date(occ.values[0]) == selected_reporting_date
                    for occ in group.occurrences
                )
            )
            scoped_dup_rows = sum(
                len(group.occurrences) - 1 for group in scoped_groups
            )
            duplicate_review_complete = not scoped_groups or all(
                duplicate_decisions.get(group.group_id) in ("remove", "keep")
                for group in scoped_groups
            )

        step1_label = "✅ Step 1: Upload & Setup"
        step2_label = (
            f"⚠️ Step 2: Schema, Project & O&M ({step2_issues} issues)"
            if step2_issues > 0
            else "✅ Step 2: Schema, Project & O&M"
        )
        if not can_consolidate:
            step3_label = "⏳ Step 3: Bucket Review & Patch"
        elif bucket_error_count > 0:
            step3_label = f"⚠️ Step 3: Bucket Review ({bucket_error_count} errors)"
        else:
            step3_label = "✅ Step 3: Bucket Review (All valid)"

        if not can_consolidate:
            step4_label = "⏳ Step 4: Date, Duplicates & Export"
        elif selected_reporting_date is None:
            step4_label = "⏳ Step 4: Date, Duplicates & Export (Select date)"
        elif scoped_dup_rows > 0 and not duplicate_review_complete:
            step4_label = f"⚠️ Step 4: Date, Duplicates & Export ({scoped_dup_rows} duplicates)"
        else:
            step4_label = "✅ Step 4: Date, Duplicates & Export (Ready)"

        # Populate Attention Required strip
        with attention_container:
            attention_items: list[tuple[str, str]] = []
            if step2_issues > 0:
                attention_items.append(
                    ("step2", f"⚠️ Jump to Schema, Project & O&M ({step2_issues} issues)")
                )
            if can_consolidate and bucket_error_count > 0:
                attention_items.append(
                    ("step3", f"⚠️ Jump to Bucket Review ({bucket_error_count} errors)")
                )
            if (
                can_consolidate
                and selected_reporting_date is not None
                and scoped_dup_rows > 0
                and not duplicate_review_complete
            ):
                attention_items.append(
                    ("step4", f"⚠️ Jump to Date & Duplicates ({scoped_dup_rows} duplicates)")
                )
            if attention_items:
                st.markdown("**Attention Required**")
                jump_cols = st.columns(len(attention_items))
                for idx, (target_view, jump_label) in enumerate(attention_items):
                    if jump_cols[idx].button(
                        jump_label,
                        key=f"attention-jump-{target_view}-{upload_key}",
                    ):
                        st.session_state["active_workflow_view"] = target_view
                        st.rerun()
            else:
                st.success(
                    "✅ All sections validated — ready to consolidate or download"
                )

        # Render Step 2
        if active_view in ("step2", "all"):
            coverage_summary = _render_coverage_summary_section(
                corrected_batch,
                master_baseline,
                upload_key,
            )
            _render_om_start_verification(
                corrected_batch,
                master_baseline,
                om_start_overrides,
                upload_key,
            )
            _render_validation_report(
                corrected_batch,
                decision_keys,
                decisions,
                header_keys,
                manual_header_rows,
                header_review_candidates,
            )
            if not can_consolidate:
                st.info(
                    "Consolidation stays disabled until every workbook has a valid "
                    "schema and Project identity, with required corrections approved."
                )
            if active_view == "step2" and st.button(
                "Next Step → Bucket Review & Direct Patch",
                key=f"next-step2-{upload_key}",
            ):
                st.session_state["active_workflow_view"] = "step3"
                st.rerun()
        else:
            coverage_summary = None

        # Render Step 1 Next button when on Step 1
        if active_view == "step1" and st.button(
            "Next Step → Schema, Project & O&M Check",
            key=f"next-step1-{upload_key}",
        ):
            st.session_state["active_workflow_view"] = "step2"
            st.rerun()

        # Render Step 3
        if active_view in ("step3", "all"):
            if can_consolidate:
                _render_full_workbook_health_summary(corrected_batch)
                uploaded_bytes_by_name = {
                    uf.name.strip(): uf.getvalue() for uf in uploaded_files
                }
                _render_bucket_validation(
                    corrected_batch.files,
                    bucket_overrides,
                    upload_key,
                    reporting_date=selected_reporting_date,
                    uploaded_bytes_by_name=uploaded_bytes_by_name,
                    om_start_overrides=om_start_overrides,
                )
            else:
                st.info(
                    "Complete Schema & Project validation in Step 2 before reviewing buckets."
                )
            if active_view == "step3" and st.button(
                "Next Step → Date Filter, Duplicates & Export",
                key=f"next-step3-{upload_key}",
            ):
                st.session_state["active_workflow_view"] = "step4"
                st.rerun()

        # Render Step 4
        if active_view in ("step4", "all"):
            if can_consolidate:
                st.subheader("Consolidation Reporting Date")
                available_dates, date_row_counts = _available_reporting_dates(
                    corrected_batch
                )
                if available_dates:
                    preview_items = [
                        f"{d.isoformat()} ({date_row_counts[d]} rows)"
                        for d in available_dates[-10:]
                    ]
                    prefix = "… " if len(available_dates) > 10 else ""
                    st.caption(
                        f"Available dates in uploaded files ({len(available_dates)} total, "
                        f"latest {available_dates[-1].isoformat()}): "
                        + prefix
                        + ", ".join(preview_items)
                    )
                    selected_reporting_date = st.selectbox(
                        "Quick-select an available date from uploaded files",
                        options=(None, *reversed(available_dates)),
                        format_func=lambda d: (
                            "All Dates (Full Sheet Scan) — choose a date to consolidate"
                            if d is None
                            else f"{d.isoformat()} ({date_row_counts[d]} rows)"
                        ),
                        key=quick_select_key,
                        help="Leave on All Dates to inspect/fix the full workbook, or pick a date to scope Bucket Validation and Start Consolidation.",
                    )
                else:
                    selected_reporting_date = None
                    st.info("No valid dates were found in the uploaded files.")

                if selected_reporting_date is not None:
                    matching_count = date_row_counts.get(selected_reporting_date, 0)
                    st.caption(
                        f"Selected Reporting Date `{selected_reporting_date.isoformat()}`: "
                        f"**{matching_count}** row(s) in uploaded files match this date."
                    )

                if selected_reporting_date is None:
                    st.info(
                        "Select a specific reporting date above to run Duplicate Review and Start Consolidation."
                    )
                else:
                    duplicate_review_complete = _render_duplicate_review(
                        scoped_groups,
                        scoped_dup_rows,
                        duplicate_decisions,
                        upload_key,
                    )
            else:
                st.info(
                    "Complete Schema & Project validation in Step 2 before selecting a reporting date."
                )

        can_start_consolidation = (
            can_consolidate
            and selected_reporting_date is not None
            and duplicate_review_complete
        )
        duplicate_decision_signature = tuple(
            sorted(duplicate_decisions.items())
        )
        workflow_signature = (
            duplicate_review_context,
            selected_reporting_date,
            duplicate_decision_signature,
        )
    else:
        step1_label = "⏳ Step 1: Upload & Setup"
        step2_label = "⏳ Step 2: Schema, Project & O&M"
        step3_label = "⏳ Step 3: Bucket Review & Patch"
        step4_label = "⏳ Step 4: Date, Duplicates & Export"
        corrected_batch = None
        can_consolidate = False
        can_start_consolidation = False
        selected_reporting_date = None
        workflow_signature = None
        duplicate_decisions = {}
        coverage_summary = None
else:
    step1_label = "⏳ Step 1: Upload & Setup"
    step2_label = "⏳ Step 2: Schema, Project & O&M"
    step3_label = "⏳ Step 3: Bucket Review & Patch"
    step4_label = "⏳ Step 4: Date, Duplicates & Export"
    st.info("No files have been uploaded. Choose one or more .xlsx or .xlsm files to begin.")
    st.session_state["duplicate_review_context"] = None
    st.session_state["duplicate_decisions"] = {}
    st.session_state.pop("consolidation_run", None)
    corrected_batch = None
    can_consolidate = False
    can_start_consolidation = False
    selected_reporting_date = None
    workflow_signature = None
    duplicate_decisions = {}
    coverage_summary = None

_nav_items = (
    ("step1", step1_label),
    ("step2", step2_label),
    ("step3", step3_label),
    ("step4", step4_label),
    ("all", "View All Sections (Full Scroll)"),
)
with nav_container:
    nav_cols = st.columns(5)
    for idx, (view_key, view_label) in enumerate(_nav_items):
        if nav_cols[idx].button(
            view_label,
            type="primary" if active_view == view_key else "secondary",
            key=f"top-nav-{view_key}",
            width="stretch",
        ):
            st.session_state["active_workflow_view"] = view_key
            st.rerun()

with sidebar_nav_container:
    for view_key, view_label in _nav_items:
        if st.button(
            view_label,
            type="primary" if active_view == view_key else "secondary",
            key=f"sidebar-nav-{view_key}",
            width="stretch",
        ):
            st.session_state["active_workflow_view"] = view_key
            st.rerun()

if active_view in ("step4", "all"):
    if st.button(
        "Start Consolidation",
        disabled=not can_start_consolidation,
        width="stretch",
        help=(
            "Resolve schema and Project findings, select a reporting date, and "
            "decide whether to remove or keep full-dataset exact duplicates."
            if not can_start_consolidation
            else "Consolidate validated workbook data."
        ),
    ):
        if corrected_batch is not None and selected_reporting_date is not None:
            with st.spinner("Consolidating validated workbooks..."):
                result = consolidate_prepared_files(
                    corrected_batch,
                    reporting_date=selected_reporting_date,
                    duplicate_decisions=duplicate_decisions,
                )
            st.session_state["consolidation_run"] = {
                "signature": workflow_signature,
                "result": result,
            }

    if workflow_signature is not None:
        consolidation_run = st.session_state.get("consolidation_run")
        if (
            consolidation_run is not None
            and consolidation_run["signature"] == workflow_signature
        ):
            _render_consolidation_result(
                consolidation_run["result"],
                coverage_summary=coverage_summary,
            )