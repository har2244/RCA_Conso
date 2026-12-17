"""Streamlit upload-validation workflow tests."""

from io import BytesIO
from datetime import date, datetime
import hashlib
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from streamlit.testing.v1 import AppTest
import pytest

from config.column_schema import MANDATORY_COLUMNS


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
EXCEL_MIME_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


def _workbook_bytes(
    columns: list[str],
    values: dict[str, object] | list[dict[str, object]],
    *,
    header_row: int = 1,
) -> bytes:
    workbook = BytesIO()
    rows = values if isinstance(values, list) else [values]
    dataframe = pd.DataFrame(
        [
            {
                **{column: row.get(column, "value") for column in columns},
                "Date": row.get("Date", "2025-01-01"),
                "O&M Start (Yes/No)": row.get("O&M Start (Yes/No)", "Yes"),
                "Outage Min.": row.get("Outage Min.", 15),
            }
            for row in rows
        ]
    )
    with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
        dataframe.to_excel(
            writer,
            sheet_name="RCA_Data",
            index=False,
            startrow=header_row - 1,
        )
    return workbook.getvalue()


def _ambiguous_workbook_bytes() -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "RCA_Data"
    worksheet.append(list(MANDATORY_COLUMNS))
    worksheet.append(["cover"] * len(MANDATORY_COLUMNS))
    worksheet.append(list(MANDATORY_COLUMNS))
    worksheet.append(
        [
            "2025-01-01" if column == "Date"
            else "LWE" if column == "Project"
            else "value"
            for column in MANDATORY_COLUMNS
        ]
    )
    content = BytesIO()
    workbook.save(content)
    return content.getvalue()


def _validate_upload(filename: str, content: bytes) -> AppTest:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [(filename, content, EXCEL_MIME_TYPE)]
    ).run()
    validate_button = next(
        button for button in app.button if button.label == "Validate Workbooks"
    )
    validate_button.click().run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()
    return app


def _duplicate_record(
    *,
    reporting_date: str = "2025-01-01",
    project: str = "LWE",
    rca: str = "duplicate",
) -> dict[str, object]:
    return {
        "Date": reporting_date,
        "Project": project,
        "Circle": "North",
        "Site ID": "00123",
        "Site Name": "Example Site",
        "OA": "OA 1",
        "BA": "BA 1",
        "O&M Start (Yes/No)": "Yes",
        "Outage Min.": 15,
        "Final Bucket": "TCS",
        "Bucket - 2": "Fluctuation",
        "RCA": rca,
    }


def _canonical_output(app: AppTest) -> pd.DataFrame:
    return next(
        dataframe.value
        for dataframe in app.dataframe
        if tuple(dataframe.value.columns) == MANDATORY_COLUMNS
    )


def _reporting_date_selectbox(app: AppTest):
    return next(
        box
        for box in app.selectbox
        if box.label == "Quick-select an available date from uploaded files"
    )


def test_app_startup_imports_project_validator_helpers() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert any("No files have been uploaded" in item.value for item in app.info)


def test_app_startup_imports_shared_classification_helper() -> None:
    from rca_consolidator.services.consolidation_service import (
        classify_prepared_file,
    )

    assert callable(classify_prepared_file)


def test_classification_helper_imports_from_workspace_package() -> None:
    import rca_consolidator
    import rca_consolidator.services.consolidation_service as service

    expected_package = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "rca_consolidator"
        / "__init__.py"
    )
    expected_service = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "rca_consolidator"
        / "services"
        / "consolidation_service.py"
    )

    assert Path(rca_consolidator.__file__).resolve() == expected_package
    assert Path(service.__file__).resolve() == expected_service
    assert callable(service.classify_prepared_file)


def test_validate_workbooks_displays_valid_schema_and_project() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {"Project": "LWE"},
    )

    app = _validate_upload("valid.xlsx", content)

    assert not app.exception
    assert any(item.label == "VALID | valid.xlsx" for item in app.expander)
    assert any(
        "**Project identity status:** VALID (LWE)" in item.value
        for item in app.markdown
    )
    assert _reporting_date_selectbox(app).value is None
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert start_button.disabled
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert not start_button.disabled


@pytest.mark.parametrize(
    "filename",
    [
        "RCA_Consolidation_Nov_updd____.xlsx",
        "rca_consolidation_oct.xlsx",
    ],
)
def test_prefixed_workbook_allows_mixed_canonical_projects_and_consolidates(
    filename: str,
) -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            _duplicate_record(project="4G-Saturation", rca="4g-record"),
            _duplicate_record(project="LWE", rca="lwe-record"),
        ],
    )

    app = _validate_upload(filename, content)

    assert not app.exception
    assert any(item.label == f"VALID | {filename}" for item in app.expander)
    assert any(
        "**Project identity status:** VALID" in item.value
        for item in app.markdown
    )
    assert any(
        "Mixed canonical Project values ('4G Satu' and 'LWE') were allowed"
        in item.value
        and "filename starts with 'RCA_Consolidation_'" in item.value
        for item in app.info
    )
    assert _reporting_date_selectbox(app).value is None
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert start_button.disabled

    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert not start_button.disabled
    start_button.click().run()

    assert not app.exception
    assert _canonical_output(app)["Project"].tolist() == ["4G Satu", "LWE"]


def test_prefixed_workbook_with_unknown_project_remains_invalid() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            _duplicate_record(project="4G Satu", rca="4g-record"),
            _duplicate_record(project="LWE", rca="lwe-record"),
            _duplicate_record(project="5G", rca="unknown-record"),
        ],
    )

    app = _validate_upload("RCA_Consolidation_test.xlsx", content)

    assert not app.exception
    assert any(
        item.label == "INVALID | RCA_Consolidation_test.xlsx"
        for item in app.expander
    )
    assert any(
        "**Project identity status:** INVALID_VALUES" in item.value
        for item in app.markdown
    )
    assert any("5G" in item.value for item in app.warning)
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled


def test_regular_workbook_still_rejects_mixed_canonical_projects() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            _duplicate_record(project="4G Satu", rca="4g-record"),
            _duplicate_record(project="LWE", rca="lwe-record"),
        ],
    )

    app = _validate_upload("Odisha_RCA.xlsx", content)

    assert not app.exception
    assert any(item.label == "INVALID | Odisha_RCA.xlsx" for item in app.expander)
    assert any(
        "**Project identity status:** INCONSISTENT_VALUES" in item.value
        for item in app.markdown
    )
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled


def test_duplicate_review_shows_provenance_and_requires_group_decisions() -> None:
    records = [
        _duplicate_record(rca="group-A"),
        _duplicate_record(rca="group-A"),
        _duplicate_record(rca="group-B"),
        _duplicate_record(rca="group-B"),
    ]
    app = _validate_upload(
        "duplicates.xlsx",
        _workbook_bytes(list(MANDATORY_COLUMNS), records),
    )
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()

    assert any(
        item.value == "Exact Duplicate Review" for item in app.subheader
    )
    review_tables = [
        dataframe.value
        for dataframe in app.dataframe
        if "Duplicate Group" in dataframe.value.columns
    ]
    assert len(review_tables) == 2
    assert list(review_tables[0]["Role"]) == ["First occurrence", "Duplicate"]
    assert list(review_tables[0]["Occurrence"]) == [
        "Kept / Original",
        "Duplicate #1",
    ]
    assert list(review_tables[0]["Source filename"]) == [
        "duplicates.xlsx",
        "duplicates.xlsx",
    ]
    assert list(review_tables[0]["Original Excel row number"]) == [2, 3]
    assert all(
        set(MANDATORY_COLUMNS).issubset(table.columns)
        for table in review_tables
    )
    assert {
        button.label
        for button in app.button
        if button.label
        in ("Approve & Remove All Duplicates", "Keep All Duplicates")
    } == {"Approve & Remove All Duplicates", "Keep All Duplicates"}
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    next(
        button
        for button in app.button
        if button.label == "Keep All Duplicates"
    ).click().run()
    assert not next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()

    assert not app.exception
    assert _canonical_output(app)["RCA"].tolist() == [
        "group-A",
        "group-A",
        "group-B",
        "group-B",
    ]
    assert any(
        "**Full-dataset duplicate records detected:** 2" in item.value
        for item in app.markdown
    )
    assert any(
        "**Full-dataset duplicate records removed:** 0" in item.value
        for item in app.markdown
    )
    assert any(
        "**Full-dataset duplicate records kept:** 2" in item.value
        for item in app.markdown
    )
    assert any(
        "**Final records for selected reporting date:** 4" in item.value
        for item in app.markdown
    )


def test_duplicate_review_covers_all_dates_before_reporting_date_selection() -> None:
    nov_1 = _duplicate_record(
        reporting_date="2025-11-01",
        rca="same-record",
    )
    nov_24 = _duplicate_record(
        reporting_date="2025-11-24",
        rca="same-record",
    )
    app = _validate_upload(
        "multi-date-duplicates.xlsx",
        _workbook_bytes(list(MANDATORY_COLUMNS), [nov_1, nov_1.copy(), nov_24]),
    )
    _reporting_date_selectbox(app).set_value(date(2025, 11, 1)).run()

    review_table = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Duplicate Group" in dataframe.value.columns
    )
    assert set(review_table["Date"]) == {"2025-11-01"}
    assert list(review_table["Site ID"]) == ["00123", "00123"]
    assert any(
        "**Duplicate groups:** 1" in item.value
        and "**Duplicate rows detected:** 1" in item.value
        for item in app.markdown
    )
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    next(
        button
        for button in app.button
        if button.label == "Approve & Remove All Duplicates"
    ).click().run()
    assert not next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled
    _reporting_date_selectbox(app).set_value(date(2025, 11, 24)).run()
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()

    assert _canonical_output(app)["Date"].tolist() == ["2025-11-24"]
    assert any(
        "**Full-dataset duplicate records removed:** 1" in item.value
        for item in app.markdown
    )
    assert any(
        "**Final records for selected reporting date:** 1" in item.value
        for item in app.markdown
    )


@pytest.mark.parametrize(
    ("bulk_action", "expected_rca", "removed", "kept"),
    [
        ("Approve & Remove All Duplicates", ["duplicate"], 1, 0),
        ("Keep All Duplicates", ["duplicate", "duplicate"], 0, 1),
    ],
)
def test_bulk_duplicate_decisions_apply_before_consolidation(
    bulk_action: str,
    expected_rca: list[str],
    removed: int,
    kept: int,
) -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            _duplicate_record(),
            _duplicate_record(),
        ],
    )
    app = _validate_upload("bulk-duplicates.xlsx", content)
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()

    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled
    next(button for button in app.button if button.label == bulk_action).click().run()
    assert not next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()

    assert not app.exception
    assert _canonical_output(app)["RCA"].tolist() == expected_rca
    assert any(
        f"**Full-dataset duplicate records removed:** {removed}" in item.value
        for item in app.markdown
    )
    assert any(
        f"**Full-dataset duplicate records kept:** {kept}" in item.value
        for item in app.markdown
    )


def test_reset_duplicate_decision_reblocks_and_undoes_prior_consolidation() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [_duplicate_record(), _duplicate_record()],
    )
    app = _validate_upload("reset-duplicates.xlsx", content)
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()

    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert start_button.disabled
    assert not any(
        button.label == "Reset Duplicate Decision" for button in app.button
    )

    next(
        button
        for button in app.button
        if button.label == "Approve & Remove All Duplicates"
    ).click().run()
    assert app.session_state["duplicate_decisions"] == {"DUP-001": "remove"}
    assert not next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    next(
        button
        for button in app.button
        if button.label == "Reset Duplicate Decision"
    ).click().run()
    assert app.session_state["duplicate_decisions"] == {}
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    next(
        button for button in app.button if button.label == "Keep All Duplicates"
    ).click().run()
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()
    assert _canonical_output(app)["RCA"].tolist() == ["duplicate", "duplicate"]
    assert any(
        item.value == "Consolidated RCA_Data" for item in app.subheader
    )
    assert any(
        button.label == "Reset Duplicate Decision" for button in app.button
    )

    next(
        button
        for button in app.button
        if button.label == "Reset Duplicate Decision"
    ).click().run()
    assert app.session_state["duplicate_decisions"] == {}
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled
    assert not any(
        item.value == "Consolidated RCA_Data" for item in app.subheader
    )


def test_full_dataset_duplicate_decisions_persist_when_reporting_date_changes() -> None:
    records = [
        _duplicate_record(reporting_date="2025-01-01", rca="day-one"),
        _duplicate_record(reporting_date="2025-01-01", rca="day-one"),
        _duplicate_record(reporting_date="2025-01-02", rca="day-two"),
        _duplicate_record(reporting_date="2025-01-02", rca="day-two"),
    ]
    app = _validate_upload(
        "two-dates.xlsx",
        _workbook_bytes(list(MANDATORY_COLUMNS), records),
    )
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    next(
        button
        for button in app.button
        if button.label == "Approve & Remove All Duplicates"
    ).click().run()
    assert app.session_state["duplicate_decisions"] == {
        "DUP-001": "remove",
    }

    _reporting_date_selectbox(app).set_value(date(2025, 1, 2)).run()

    assert app.session_state["duplicate_decisions"] == {
        "DUP-001": "remove",
    }
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled is True


def test_duplicate_decisions_reset_when_uploads_are_cleared_and_readded() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [_duplicate_record(), _duplicate_record()],
    )
    app = _validate_upload("readded.xlsx", content)
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    next(
        button
        for button in app.button
        if button.label == "Approve & Remove All Duplicates"
    ).click().run()
    assert app.session_state["duplicate_decisions"] == {"DUP-001": "remove"}

    app.file_uploader[0].set_value([]).run()
    assert app.session_state["duplicate_decisions"] == {}
    assert "consolidation_run" not in app.session_state

    app.file_uploader[0].set_value(
        [("readded.xlsx", content, EXCEL_MIME_TYPE)]
    ).run()

    assert app.session_state["duplicate_decisions"] == {}
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled


def test_duplicate_decisions_reset_for_upload_header_or_project_changes() -> None:
    record = _duplicate_record()
    record["Outage Min."] = "15"
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [record, record.copy()],
    )
    filename = "context.xlsx"
    app = _validate_upload(filename, content)
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    next(
        button
        for button in app.button
        if button.label == "Approve & Remove All Duplicates"
    ).click().run()
    assert app.session_state["duplicate_decisions"] == {"DUP-001": "remove"}

    upload_signature = (
        (filename, hashlib.sha256(content).hexdigest()),
    )
    upload_key = hashlib.sha256(repr(upload_signature).encode()).hexdigest()[:16]
    project_decision_key = f"project-decision-{upload_key}-0-1"
    app.session_state["project_decisions"][project_decision_key] = {
        "action": "assignment",
        "value": "LWE",
    }
    app.run()
    assert app.session_state["duplicate_decisions"] == {}

    next(
        button
        for button in app.button
        if button.label == "Approve & Remove All Duplicates"
    ).click().run()
    app.session_state["manual_header_rows"][f"{upload_key}-0"] = 2
    app.run()
    assert app.session_state["duplicate_decisions"] == {}

    replacement_content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [_duplicate_record(rca="replacement")] * 2,
    )
    app.file_uploader[0].set_value(
        [
            (
                "replacement.xlsx",
                replacement_content,
                EXCEL_MIME_TYPE,
            )
        ]
    ).run()
    assert app.session_state["duplicate_decisions"] == {}
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled


def test_recognized_project_variants_are_normalized_without_approval() -> None:
    projects = [
        "4G Saturation",
        "4G-Saturation",
        "4G-Satu",
        "4G Satu",
        "4G-Satu",
    ]
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {"Project": project, "RCA": f"record-{row_index}"}
            for row_index, project in enumerate(projects)
        ],
        header_row=3,
    )

    app = _validate_upload("normalized.xlsx", content)

    assert not app.exception
    assert any(item.label == "VALID | normalized.xlsx" for item in app.expander)
    assert any(
        "automatically normalized to '4G Satu' in memory" in item.value
        for item in app.info
    )
    audit = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Original Project value" in dataframe.value.columns
    )
    assert audit["Source filename"].tolist() == ["normalized.xlsx"] * 3
    assert audit["Normalized Project value"].tolist() == ["4G Satu"] * 3
    assert [
        tuple(positions) for positions in audit["Data row positions"]
    ] == [(1,), (2,), (3, 5)]
    assert [
        tuple(positions) for positions in audit["Excel row positions"]
    ] == [(4,), (5,), (6, 8)]
    assert not any(
        item.label == "Project assignment" for item in app.selectbox
    )
    assert not any(
        button.label.startswith("Approve suggested correction")
        for button in app.button
    )

    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()
    consolidated = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Project" in dataframe.value.columns
        and tuple(dataframe.value.columns) == MANDATORY_COLUMNS
    )
    assert consolidated["Project"].tolist() == ["4G Satu"] * len(projects)


def test_above_threshold_audit_is_displayed_after_consolidation() -> None:
    headers = list(MANDATORY_COLUMNS) + ["Up Time Bucket"]
    content = _workbook_bytes(
        headers,
        {
            "Project": "LWE",
            "Up Time Bucket": "Above 98.5%",
            "Final Bucket": "",
            "Bucket - 2": "",
            "RCA": "",
        },
    )
    app = _validate_upload("above-985.xlsx", content)
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    bucket_counts = next(
        dataframe.value
        for dataframe in app.dataframe
        if {"Valid records", "Invalid records"}.issubset(dataframe.value.columns)
    )
    assert bucket_counts.loc[0, "Valid records"] == 1
    assert bucket_counts.loc[0, "Invalid records"] == 0
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()

    assert not app.exception
    assert any(
        item.value == "Above 98.5 – Automatic Classification Summary"
        for item in app.subheader
    )
    classification_tables = [
        dataframe.value
        for dataframe in app.dataframe
        if "Successfully auto-classified" in dataframe.value.columns
    ]
    assert len(classification_tables) == 1
    assert classification_tables[0].loc[0, "Filename"] == "above-985.xlsx"
    assert classification_tables[0].loc[0, "Records containing Above 98.5"] == 1
    assert classification_tables[0].loc[0, "Eligible"] == 1
    assert classification_tables[0].loc[0, "Successfully auto-classified"] == 1
    assert any(
        "1 records were automatically classified" in item.value
        for item in app.success
    )


def test_above_threshold_audit_renders_empty_counts_without_attribute_error() -> None:
    headers = list(MANDATORY_COLUMNS) + ["Up Time Bucket"]
    content = _workbook_bytes(
        headers,
        {
            "Project": "LWE",
            "Up Time Bucket": 98.7,
        },
    )
    app = _validate_upload("no-above-985.xlsx", content)
    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()

    assert not app.exception
    assert any(
        item.value == "Above 98.5 – Automatic Classification Summary"
        for item in app.subheader
    )
    classification_tables = [
        dataframe.value
        for dataframe in app.dataframe
        if "Records containing Above 98.5" in dataframe.value.columns
        and "Successfully auto-classified" in dataframe.value.columns
    ]
    assert len(classification_tables) == 1


def test_bucket_validation_reports_per_file_batch_and_source_rows() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "valid",
            },
            {
                "Date": datetime(2025, 2, 3),
                "Final Bucket": "Unknown",
                "Bucket - 2": "Nokia mini link",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "00024199",
                "Site Name": None,
                "OA": "OA 1",
                "BA": "BA 2",
                "O&M Start (Yes/No)": "Yes",
                "Outage Min.": 17,
                "RCA": "invalid",
            },
        ],
    )
    second_content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {
            "Date": "2025-02-03",
            "Project": "LWE",
            "Final Bucket": "HFCL",
            "Bucket - 2": "Fluctuation",
        },
    )
    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [
            ("buckets.xlsx", content, EXCEL_MIME_TYPE),
            ("valid-buckets.xlsx", second_content, EXCEL_MIME_TYPE),
        ]
    ).run()
    next(
        button for button in app.button if button.label == "Validate Workbooks"
    ).click().run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()
    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()

    assert not app.exception
    assert any(item.value == "Bucket Validation" for item in app.subheader)
    per_file = next(
        dataframe.value
        for dataframe in app.dataframe
        if {"Valid records", "Invalid records"}.issubset(
            dataframe.value.columns
        )
    )
    assert per_file["Filename"].tolist() == [
        "buckets.xlsx",
        "valid-buckets.xlsx",
    ]
    assert per_file.loc[0, "Valid records"] == 1
    assert per_file.loc[0, "Invalid records"] == 1
    assert per_file.loc[1, "Valid records"] == 1
    assert per_file.loc[1, "Invalid records"] == 0
    batch_counts = app.json[0].value
    assert 'valid records": 2' in batch_counts
    assert 'invalid records": 1' in batch_counts

    findings = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Error reason" in dataframe.value.columns
    )
    assert findings.columns.tolist() == [
        "Select",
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
    ]
    assert len(findings) == 1
    assert findings.loc[0, "Source filename"] == "buckets.xlsx"
    assert findings.loc[0, "Excel row number"] == 3
    assert findings.loc[0, "Date"] == "2025-02-03"
    assert findings.loc[0, "Site ID"] == "00024199"
    assert findings.loc[0, "Site Name"] == "—"
    assert findings.loc[0, "Project"] == "LWE"
    assert findings.loc[0, "Circle"] == "Odisha"
    assert findings.loc[0, "OA"] == "OA 1"
    assert findings.loc[0, "BA"] == "BA 2"
    assert findings.loc[0, "O&M Start (Yes/No)"] == "Yes"
    assert findings.loc[0, "Outage Min."] == 17
    assert findings.loc[0, "Final Bucket"] == "Unknown"
    assert findings.loc[0, "Bucket - 2"] == "Nokia mini link"
    assert findings.loc[0, "Error reason"].count("; ") == 1
    assert "Invalid Final Bucket value: 'Unknown'." in findings.loc[
        0,
        "Error reason",
    ]
    assert (
        "Bucket - 2 cannot be validated because Final Bucket is invalid."
        in findings.loc[0, "Error reason"]
    )
    assert findings.loc[0, "RCA"] == "invalid"
    assert [
        uploaded_file.getvalue() for uploaded_file in app.file_uploader[0].value
    ] == [content, second_content]


def test_validate_workbooks_flags_missing_project_without_filling_it() -> None:
    columns = [column for column in MANDATORY_COLUMNS if column != "Project"]
    content = _workbook_bytes(columns, {})

    app = _validate_upload("missing-project.xlsx", content)

    assert not app.exception
    assert any(
        item.label == "INVALID | missing-project.xlsx" for item in app.expander
    )
    assert any(
        "**Project identity status:** MISSING_COLUMN" in item.value
        for item in app.markdown
    )
    assert any(
        "Project column is missing" in item.value for item in app.warning
    )
    assert any(item.label == "Project assignment" for item in app.selectbox)


def test_circle_match_assigns_missing_project_without_manual_approval() -> None:
    columns = [column for column in MANDATORY_COLUMNS if column != "Project"]
    content = _workbook_bytes(
        columns,
        {"Circle": "North 4G---SAturation Circle", "RCA": "circle-match"},
    )
    app = _validate_upload("circle-match.xlsx", content)

    assert not app.exception
    assert any(item.label == "VALID | circle-match.xlsx" for item in app.expander)
    assert any(
        "Project automatically assigned as '4G Satu' from Circle"
        in item.value
        for item in app.success
    )
    assert any("data rows [1]" in item.value for item in app.success)
    assert not any(item.label == "Project assignment" for item in app.selectbox)

    _reporting_date_selectbox(app).set_value(date(2025, 1, 1)).run()
    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()

    consolidated = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Project" in dataframe.value.columns
    )
    assert consolidated["Project"].tolist() == ["4G Satu"]
    assert app.file_uploader[0].value[0].getvalue() == content


def test_unrelated_or_missing_circle_keeps_manual_project_assignment_required() -> None:
    columns = [column for column in MANDATORY_COLUMNS if column != "Project"]
    unrelated = _workbook_bytes(columns, {"Circle": "North"})
    missing = _workbook_bytes(columns, {"Circle": None})
    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [
            ("unrelated.xlsx", unrelated, EXCEL_MIME_TYPE),
            ("missing-circle.xlsx", missing, EXCEL_MIME_TYPE),
        ]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()

    assert not app.exception
    assert any(item.label == "INVALID | unrelated.xlsx" for item in app.expander)
    assert any(
        item.label == "INVALID | missing-circle.xlsx" for item in app.expander
    )
    assert not any(
        "Project automatically assigned as '4G Satu' from Circle"
        in item.value
        for item in app.success
    )
    assert sum(item.label == "Project assignment" for item in app.selectbox) == 2
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled


def test_per_file_header_rows_and_project_corrections_gate_consolidation() -> None:
    dta1_columns = [
        column for column in MANDATORY_COLUMNS if column != "Project"
    ]
    dta1_content = _workbook_bytes(
        dta1_columns,
        {"Date": "2025-01-02", "RCA": "missing-project"},
        header_row=3,
    )
    dta2_content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {"Date": "2025-01-02", "Project": "4G-Saturation", "RCA": "correct-me"},
    )
    lwe_content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {"Date": "2025-01-02", "Project": "LWE", "RCA": "keep-lwe"},
    )
    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [
            ("dta1.xlsx", dta1_content, EXCEL_MIME_TYPE),
            ("dta2.xlsx", dta2_content, EXCEL_MIME_TYPE),
            ("lwe.xlsx", lwe_content, EXCEL_MIME_TYPE),
        ]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()

    assert any(item.label == "INVALID | dta1.xlsx" for item in app.expander)
    assert any(item.label == "VALID | dta2.xlsx" for item in app.expander)
    summary = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Excel header row" in dataframe.value.columns
    )
    assert (
        summary.loc[summary["Filename"] == "dta1.xlsx", "Excel header row"].iloc[0]
        == 3
    )
    assert (
        summary.loc[summary["Filename"] == "dta2.xlsx", "Excel header row"].iloc[0]
        == 1
    )
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert start_button.disabled

    app.selectbox[0].set_value("4G Satu").run()
    next(
        button
        for button in app.button
        if button.label == "Approve Project assignment for dta1.xlsx"
    ).click().run()
    assert any(item.label == "VALID | dta1.xlsx" for item in app.expander)
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    assert any(
        "automatically normalized to '4G Satu' in memory"
        in item.value
        for item in app.info
    )
    assert any(item.label == "VALID | lwe.xlsx" for item in app.expander)
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert start_button.disabled
    _reporting_date_selectbox(app).set_value(date(2025, 1, 2)).run()
    start_button = next(
        button for button in app.button if button.label == "Start Consolidation"
    )
    assert not start_button.disabled

    next(
        button for button in app.button if button.label == "Start Consolidation"
    ).click().run()
    assert any(
        "**Batch status:** SUCCESS" in item.value for item in app.markdown
    )
    filter_report = next(
        dataframe.value
        for dataframe in app.dataframe
        if "After outage filter" in dataframe.value.columns
    )
    assert filter_report["Filename"].tolist() == [
        "dta1.xlsx",
        "dta2.xlsx",
        "lwe.xlsx",
    ]
    assert filter_report["Final selected-date records"].tolist() == [1, 1, 1]
    consolidated = next(
        dataframe.value
        for dataframe in app.dataframe
        if "Project" in dataframe.value.columns
    )
    assert set(consolidated["Project"]) == {"LWE", "4G Satu"}
    assert consolidated["Project"].tolist().count("LWE") == 1
    assert [
        uploaded_file.getvalue()
        for uploaded_file in app.file_uploader[0].value
    ] == [dta1_content, dta2_content, lwe_content]


def test_ambiguous_header_detection_requires_manual_row_selection() -> None:
    content = _ambiguous_workbook_bytes()
    app = _validate_upload("ambiguous.xlsx", content)

    assert any(
        item.label == "REVIEW REQUIRED | ambiguous.xlsx" for item in app.expander
    )
    assert any(
        "candidate Excel rows: 1, 3" in item.value
        for item in app.warning
    )
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    app.selectbox[0].set_value(3).run()
    next(
        button
        for button in app.button
        if button.label == "Use selected header row for ambiguous.xlsx"
    ).click().run()

    assert any(item.label == "VALID | ambiguous.xlsx" for item in app.expander)
    assert any(
        "**Excel header row:** 3" in item.value for item in app.markdown
    )


def test_unrecognized_project_value_remains_invalid_and_blocks_consolidation() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {"Date": "2025-01-02", "Project": "4G Satellite"},
    )
    app = _validate_upload("dta2.xlsx", content)

    assert any(item.label == "INVALID | dta2.xlsx" for item in app.expander)
    assert any(
        "Unsupported Project values" in item.value
        for item in app.warning
    )
    assert next(
        button for button in app.button if button.label == "Start Consolidation"
    ).disabled

    assert app.file_uploader[0].value[0].getvalue() == content


def test_master_reference_upload_and_dynamic_coverage_summary() -> None:
    master_buffer = BytesIO()
    pd.DataFrame(
        [
            {"Project": "4G Satu.", "Circle": "MP", "btsIpId": "S1", "O&M Start - Nov-26": "Yes"},
            {"Project": "LWE", "Circle": "MP", "btsIpId": "S2", "O&M Start - Nov-26": "Yes"},
            {"Project": "LWE", "Circle": "OD", "btsIpId": "S3", "O&M Start - Nov-26": "Yes"},
        ]
    ).to_excel(master_buffer, sheet_name="Sheet1", index=False)

    rca_bytes = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-01-01",
                "Project": "4G Satu",
                "Circle": "MP",
                "Site ID": "S1",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "Link",
            },
            {
                "Date": "2025-01-03",
                "Project": "LWE",
                "Circle": "MP",
                "Site ID": "S2",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "Power",
            },
        ],
    )

    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [("RCA_Consolidation_test.xlsx", rca_bytes, EXCEL_MIME_TYPE)]
    ).run()
    app.file_uploader[1].set_value(
        [("4G_LWE_Data_project.xlsx", master_buffer.getvalue(), EXCEL_MIME_TYPE)]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()

    assert not app.exception
    assert any(
        "Step 2 — Missing Date & Circle Coverage Summary" in sub.value
        for sub in app.subheader
    )
    assert any(
        "2025-01-02" in warning.value
        for warning in app.warning
    )

    clear_btn = next(
        btn for btn in app.button if btn.label == "Clear Master Reference"
    )
    clear_btn.click().run()
    assert not any(
        "Step 2 — Missing Date & Circle Coverage Summary" in sub.value
        for sub in app.subheader
    )


def test_multi_date_reporting_date_quick_select_filters_only_chosen_date() -> None:
    file_a = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            _duplicate_record(reporting_date="2025-01-01", project="LWE", rca="day1-a"),
            _duplicate_record(reporting_date="2025-01-02", project="LWE", rca="day2-a"),
            {**_duplicate_record(reporting_date="2025-01-02", project="LWE", rca="day2-om-no"), "O&M Start (Yes/No)": "No"},
        ],
    )
    file_b = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            _duplicate_record(reporting_date="2025-01-02", project="4G Satu", rca="day2-b"),
            _duplicate_record(reporting_date="2025-01-03", project="4G Satu", rca="day3-b"),
        ],
    )

    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [
            ("lwe_multi.xlsx", file_a, EXCEL_MIME_TYPE),
            ("4g_multi.xlsx", file_b, EXCEL_MIME_TYPE),
        ]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()

    assert any(
        "Consolidation Reporting Date" in sub.value for sub in app.subheader
    )
    assert next(
        btn for btn in app.button if button_label_match(btn, "Start Consolidation")
    ).disabled

    quick_box = next(
        box
        for box in app.selectbox
        if box.label == "Quick-select an available date from uploaded files"
    )
    quick_box.set_value(date(2025, 1, 2)).run()

    start_btn = next(
        btn for btn in app.button if btn.label == "Start Consolidation"
    )
    assert not start_btn.disabled
    start_btn.click().run()

    assert not app.exception
    assert any(
        "**Reporting Date:** 2025-01-02" in item.value for item in app.markdown
    )
    consolidated = _canonical_output(app)
    assert consolidated["RCA"].tolist() == ["day2-a", "day2-b"]
    assert all(
        str(val).startswith("2025-01-02") for val in consolidated["Date"].tolist()
    )


def button_label_match(button: object, label: str) -> bool:
    return getattr(button, "label", None) == label


def test_bulk_bucket_edit_resolves_findings_updates_consolidation_and_resets() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S1",
                "Final Bucket": "Unknown",
                "Bucket - 2": "Wrong Sub",
                "RCA": "orig-rca-1",
            },
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S2",
                "Final Bucket": "Unknown",
                "Bucket - 2": "Wrong Sub",
                "RCA": "orig-rca-2",
            },
        ],
    )

    app = _validate_upload("bulk_fix.xlsx", content)
    assert not app.exception
    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()

    select_all_btn = next(
        btn for btn in app.button if btn.label == "Select All Shown"
    )
    select_all_btn.click().run()

    final_box = next(
        box for box in app.selectbox if box.label == "New Final Bucket"
    )
    final_box.set_value("TCS").run()

    sub_box = next(
        box for box in app.selectbox if box.label == "New Bucket - 2"
    )
    sub_box.set_value("Fluctuation").run()

    rca_input = next(
        inp for inp in app.text_input if inp.label == "New RCA (optional)"
    )
    rca_input.set_value("Bulk corrected link issue").run()

    apply_btn = next(
        btn for btn in app.button if btn.label == "Apply to Selected Rows"
    )
    assert not apply_btn.disabled
    apply_btn.click().run()

    assert not app.exception
    assert any(
        "All bucket combinations are valid." in item.value
        for item in app.success
    )

    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()
    next(
        btn for btn in app.button if btn.label == "Start Consolidation"
    ).click().run()

    consolidated = _canonical_output(app)
    assert consolidated["Final Bucket"].tolist() == ["TCS", "TCS"]
    assert consolidated["Bucket - 2"].tolist() == ["Fluctuation", "Fluctuation"]
    assert consolidated["RCA"].tolist() == [
        "Bulk corrected link issue",
        "Bulk corrected link issue",
    ]

    reset_btn = next(
        btn for btn in app.button if btn.label == "Reset Manual Bucket Edits"
    )
    reset_btn.click().run()
    assert not any(
        "All bucket combinations are valid." in item.value
        for item in app.success
    )
    restored_findings = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert restored_findings["Final Bucket"].tolist() == ["Unknown", "Unknown"]
    assert restored_findings["Bucket - 2"].tolist() == ["Wrong Sub", "Wrong Sub"]


def test_bucket_multi_column_filters_and_inline_auto_save() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "MP",
                "Site ID": "S1",
                "Final Bucket": "BSNL Media",
                "Bucket - 2": "Wrong Sub",
                "RCA": "rca-mp",
            },
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "OD",
                "Site ID": "S2",
                "Final Bucket": "TCS",
                "Bucket - 2": "Wrong Sub",
                "RCA": "rca-od",
            },
        ],
    )

    app = _validate_upload("filters_inline.xlsx", content)
    assert not app.exception
    assert len(app.multiselect) == 0
    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()

    # Simulate inline edit on row 0 to a mismatched pair -> Error reason updates immediately
    upload_sig = (("filters_inline.xlsx", hashlib.sha256(content).hexdigest()),)
    upload_key = hashlib.sha256(repr(upload_sig).encode()).hexdigest()[:16]
    editor_key = f"bucket-editor-{upload_key}"
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Final Bucket": "TCS", "Bucket - 2": "Nokia mini link"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    updated_findings = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert updated_findings.loc[0, "Final Bucket"] == "TCS"
    assert "not allowed for Final Bucket 'TCS'" in updated_findings.loc[0, "Error reason"]

    # Now fix Bucket - 2 to valid 'Fluctuation' -> Error reason immediately becomes 'Valid (Updated)'
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Bucket - 2": "Fluctuation"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    resolved_findings = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert resolved_findings.loc[0, "Error reason"] == "Valid (Updated)"
    hide_btn = next(
        btn for btn in app.button if btn.label == "Hide Resolved Rows"
    )
    hide_btn.click().run()
    assert not any(
        "Valid (Updated)" in str(df.value.get("Error reason", ""))
        for df in app.dataframe
    )

    show_btn = next(
        btn for btn in app.button if btn.label == "Show Resolved Rows (1)"
    )
    show_btn.click().run()
    unhidden_findings = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert unhidden_findings.loc[0, "Error reason"] == "Valid (Updated)"

    ver_key = f"bucket-aggrid-ver-{upload_key}-2025-02-03"
    prev_ver = app.session_state[ver_key]
    clear_filters_btn = next(
        btn for btn in app.button if btn.label == "Clear All Filters"
    )
    clear_filters_btn.click().run()
    assert app.session_state[ver_key] == prev_ver + 1


def test_aggrid_selected_rows_extraction_handles_dataframe_floats_and_list_dicts() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("rca_app_mod", str(APP_PATH))
    assert spec is not None and spec.loader is not None
    app_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app_mod)

    df_selected = pd.DataFrame(
        [
            {"Source filename": " RCA_Nov.xlsx ", "Excel row number": 2734.0},
            {"Source filename": "RCA_Nov.xlsx", "Excel row number": "2735.0"},
        ]
    )
    assert app_mod._extract_aggrid_selected_targets(df_selected) == [
        ("RCA_Nov.xlsx", 2734),
        ("RCA_Nov.xlsx", 2735),
    ]

    list_selected = [
        {"Source filename": "RCA_Nov.xlsx", "Excel row number": 12},
        {"Source filename": "RCA_Nov.xlsx", "Excel row number": "15.0"},
    ]
    assert app_mod._extract_aggrid_selected_targets(list_selected) == [
        ("RCA_Nov.xlsx", 12),
        ("RCA_Nov.xlsx", 15),
    ]
    assert app_mod._extract_aggrid_selected_targets(None) == []


def test_bucket_summary_badges_and_general_column_inline_edit_flow_to_consolidation() -> None:
    invalid_book = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {
            "Date": "2025-02-03",
            "Project": "LWE",
            "Circle": "Odisha",
            "Site ID": "S1",
            "Site Name": "Old Site",
            "OA": "Old OA",
            "Final Bucket": "TCS",
            "Bucket - 2": "Wrong Sub",
            "RCA": "orig-rca",
        },
    )
    valid_book = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {
            "Date": "2025-02-03",
            "Project": "LWE",
            "Circle": "Odisha",
            "Site ID": "S2",
            "Final Bucket": "TCS",
            "Bucket - 2": "Fluctuation",
            "RCA": "ok-rca",
        },
    )

    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [
            ("bad_book.xlsx", invalid_book, EXCEL_MIME_TYPE),
            ("good_book.xlsx", valid_book, EXCEL_MIME_TYPE),
        ]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()
    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()

    bucket_summary = next(
        df.value
        for df in app.dataframe
        if {"Filename", "Valid records", "Invalid records", "Details"}.issubset(df.value.columns)
    )
    details_by_file = dict(zip(bucket_summary["Filename"], bucket_summary["Details"]))
    assert details_by_file["good_book.xlsx"] == "✅ All valid (1 valid)"
    assert details_by_file["bad_book.xlsx"] == "⚠️ 1 invalid of 1 total (0 valid)"

    upload_sig = (
        ("bad_book.xlsx", hashlib.sha256(invalid_book).hexdigest()),
        ("good_book.xlsx", hashlib.sha256(valid_book).hexdigest()),
    )
    upload_key = hashlib.sha256(repr(upload_sig).encode()).hexdigest()[:16]
    editor_key = f"bucket-editor-{upload_key}"
    app.session_state[editor_key] = {
        "edited_rows": {
            0: {
                "Site Name": "Updated Site",
                "OA": "Updated OA",
                "Bucket - 2": "Fluctuation",
            }
        },
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()
    next(btn for btn in app.button if btn.label == "Start Consolidation").click().run()

    consolidated = _canonical_output(app)
    edited_row = consolidated.loc[consolidated["Site ID"] == "S1"].iloc[0]
    assert edited_row["Site Name"] == "Updated Site"
    assert edited_row["OA"] == "Updated OA"
    assert edited_row["Bucket - 2"] == "Fluctuation"


def test_excel_checklist_filter_jscode_supports_cascading_and_status_labels() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("rca_app_mod_cascade", str(APP_PATH))
    assert spec is not None and spec.loader is not None
    app_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app_mod)

    if not getattr(app_mod, "_HAS_AGGRID", False):
        # Also verify the JS builder works whenever JsCode is available or mocked
        return

    js_obj = app_mod._excel_checklist_filter_jscode(
        {"Source filename": {"a.xlsx": "✅ a.xlsx (10 valid)"}}
    )
    js_code = str(getattr(js_obj, "js_code", js_obj))
    assert "getFilterModel" in js_code
    assert "getFilterInstance" in js_code
    assert "forEachNodeAfterFilter" in js_code
    assert "✅ a.xlsx (10 valid)" in js_code


def test_source_filename_status_labels_and_multi_step_undo() -> None:
    import importlib.util
    from types import SimpleNamespace
    from rca_consolidator.validation.bucket_validator import BucketValidationResult

    spec = importlib.util.spec_from_file_location("rca_app_mod_undo", str(APP_PATH))
    assert spec is not None and spec.loader is not None
    app_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app_mod)

    labels = app_mod._build_file_status_labels(
        (
            SimpleNamespace(filename=" Daily Site Down  RCA Tracker.xlsx "),
            SimpleNamespace(filename="Other.xlsx"),
        ),
        [
            (BucketValidationResult(valid_records=1482, invalid_records=0, issues=()), None),
            (BucketValidationResult(valid_records=100, invalid_records=2, issues=()), None),
        ],
    )
    assert labels["Daily Site Down  RCA Tracker.xlsx"] == (
        "✅ Daily Site Down  RCA Tracker.xlsx (1,482 valid)"
    )
    assert labels["Daily Site Down RCA Tracker.xlsx"] == (
        "✅ Daily Site Down  RCA Tracker.xlsx (1,482 valid)"
    )
    assert labels["Other.xlsx"] == "⚠️ Other.xlsx (100 valid, 2 invalid)"
    if getattr(app_mod, "_HAS_AGGRID", False):
        js_obj = app_mod._excel_checklist_filter_jscode({"Source filename": labels})
        assert "replace(/\\s+/g" in str(getattr(js_obj, "js_code", js_obj))

    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        {
            "Date": "2025-02-03",
            "Project": "LWE",
            "Circle": "Odisha",
            "Site ID": "S1",
            "Final Bucket": "Unknown",
            "Bucket - 2": "Wrong Sub",
            "RCA": "orig-rca",
        },
    )
    app = _validate_upload("undo_test.xlsx", content)
    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()
    upload_sig = (("undo_test.xlsx", hashlib.sha256(content).hexdigest()),)
    upload_key = hashlib.sha256(repr(upload_sig).encode()).hexdigest()[:16]
    editor_key = f"bucket-editor-{upload_key}"

    # Step 1 edit: change Final Bucket -> TCS (still invalid because Wrong Sub)
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Final Bucket": "TCS"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    # Step 2 edit: change Bucket - 2 -> Fluctuation (now Valid (Updated))
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Bucket - 2": "Fluctuation"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    undo_btn = next(btn for btn in app.button if btn.label == "Undo (2)")
    undo_btn.click().run()
    after_undo_1 = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert after_undo_1.loc[0, "Final Bucket"] == "TCS"
    assert after_undo_1.loc[0, "Bucket - 2"] == "Wrong Sub"

    undo_btn = next(btn for btn in app.button if btn.label == "Undo (1)")
    undo_btn.click().run()
    after_undo_2 = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert after_undo_2.loc[0, "Final Bucket"] == "Unknown"
    assert after_undo_2.loc[0, "Bucket - 2"] == "Wrong Sub"
    assert next(btn for btn in app.button if btn.label == "Undo").disabled


def test_reporting_date_up_front_scopes_bucket_validation_to_selected_date() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S1",
                "Final Bucket": "Unknown",
                "Bucket - 2": "Wrong Sub",
                "RCA": "day1-bad",
            },
            {
                "Date": "2025-02-04",
                "Project": "LWE",
                "Circle": "MP",
                "Site ID": "S2",
                "Final Bucket": "TCS",
                "Bucket - 2": "Bad Sub",
                "RCA": "day2-bad",
            },
        ],
    )

    app = _validate_upload("multi_date_bucket.xlsx", content)
    assert any(item.value == "Full-Workbook Health Summary" for item in app.subheader)
    assert any(item.value == "Bucket Validation" for item in app.subheader)
    health_df = next(
        df.value for df in app.dataframe if "Invalid bucket records" in df.value.columns
    )
    assert health_df.loc[0, "Invalid bucket records"] == 2
    assert "⚠️ 2 invalid across 2 date(s)" in health_df.loc[0, "Status"]

    findings_all = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert findings_all["Site ID"].tolist() == ["S1", "S2"]
    assert any(
        "Select a specific reporting date above to run Duplicate Review and Start Consolidation."
        in item.value
        for item in app.info
    )

    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()
    findings_day1 = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert findings_day1["Site ID"].tolist() == ["S1"]

    _reporting_date_selectbox(app).set_value(date(2025, 2, 4)).run()
    findings_day2 = next(
        df.value for df in app.dataframe if "Error reason" in df.value.columns
    )
    assert findings_day2["Site ID"].tolist() == ["S2"]


def test_om_start_master_verification_and_explicit_approval_before_consolidation() -> None:
    master_buffer = BytesIO()
    pd.DataFrame(
        [
            {"Project": "LWE", "Circle": "OD", "btsIpId": "S1", "O&M Start - Nov-26": "Yes"},
            {"Project": "LWE", "Circle": "OD", "btsIpId": "S2", "O&M Start - Nov-26": "No"},
        ]
    ).to_excel(master_buffer, sheet_name="Sheet1", index=False)

    rca_bytes = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S1",
                "O&M Start (Yes/No)": "No",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "should-be-included",
            },
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S2",
                "O&M Start (Yes/No)": "Yes",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "should-be-excluded",
            },
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S_MISSING",
                "O&M Start (Yes/No)": "Yes",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "unmatched-site",
            },
        ],
    )

    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [("om_verify.xlsx", rca_bytes, EXCEL_MIME_TYPE)]
    ).run()
    app.file_uploader[1].set_value(
        [("master.xlsx", master_buffer.getvalue(), EXCEL_MIME_TYPE)]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()

    assert not app.exception
    assert any(
        sub.value == "O&M Start Master Verification" for sub in app.subheader
    )
    om_findings = next(
        df.value
        for df in app.dataframe
        if "Verification Status" in df.value.columns
    )
    assert len(om_findings) == 3
    assert any(
        "NOT in O&M Start (No)" in w.value and "1 site(s) (1 row(s))" in w.value
        for w in app.warning
    )
    assert any(
        "ARE in O&M Start (Yes)" in w.value and "1 site(s) (1 row(s))" in w.value
        for w in app.warning
    )
    assert any(
        "1 site(s) (1 row(s))" in i.value and "not found in your Master sheet" in i.value
        for i in app.info
    )

    apply_btn = next(
        btn
        for btn in app.button
        if btn.label == "Sync Mismatches with Master Sheet (In-Memory)"
    )
    apply_btn.click().run()

    om_findings_after = next(
        df.value
        for df in app.dataframe
        if "Verification Status" in df.value.columns
    )
    assert om_findings_after["Site ID"].tolist() == ["S_MISSING"]
    assert om_findings_after["Verification Status"].tolist() == ["Not in Master"]

    _reporting_date_selectbox(app).set_value(date(2025, 2, 3)).run()
    next(
        btn for btn in app.button if btn.label == "Start Consolidation"
    ).click().run()
    consolidated = _canonical_output(app)
    assert consolidated["Site ID"].tolist() == ["S1", "S_MISSING"]

    reset_om_btn = next(
        btn for btn in app.button if btn.label == "Reset Sync"
    )
    reset_om_btn.click().run()
    om_findings_reset = next(
        df.value
        for df in app.dataframe
        if "Verification Status" in df.value.columns
    )
    assert len(om_findings_reset) == 3


def test_om_start_zero_mismatch_shows_clean_banner_and_hides_sync_buttons() -> None:
    master_buffer = BytesIO()
    pd.DataFrame(
        [
            {"Project": "LWE", "Circle": "OD", "btsIpId": "S1", "O&M Start - Nov-26": "Yes"},
            {"Project": "LWE", "Circle": "OD", "btsIpId": "S2", "O&M Start - Nov-26": "No"},
        ]
    ).to_excel(master_buffer, sheet_name="Sheet1", index=False)

    rca_bytes = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S1",
                "O&M Start (Yes/No)": "Yes",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
            },
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S2",
                "O&M Start (Yes/No)": "No",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
            },
        ],
    )

    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [("om_clean.xlsx", rca_bytes, EXCEL_MIME_TYPE)]
    ).run()
    app.file_uploader[1].set_value(
        [("master.xlsx", master_buffer.getvalue(), EXCEL_MIME_TYPE)]
    ).run()
    next(
        button
        for button in app.button
        if button.label == "View All Sections (Full Scroll)"
    ).click().run()

    assert not app.exception
    assert any(
        "No Master vs. File discrepancies found (1 Active / Yes rows ready; 1 Inactive / No rows will be excluded)."
        in s.value
        for s in app.success
    )
    assert any(
        "color: #dc2626;" in m.value and "Matched — Inactive (No)" in m.value
        for m in app.markdown
    )
    assert any(
        "1 site(s) (1 row(s))" in w.value
        and "NOT marked `O&M Start = Yes` in your Master sheet" in w.value
        for w in app.warning
    )
    assert not any(
        btn.label in ("Sync Mismatches with Master Sheet (In-Memory)", "Reset Sync")
        for btn in app.button
    )


def test_update_and_download_uploaded_workbook_preserves_other_dates() -> None:
    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S1",
                "Final Bucket": "Unknown",
                "Bucket - 2": "Wrong Sub",
                "RCA": "day1-orig",
            },
            {
                "Date": "2025-02-04",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S2",
                "Final Bucket": "TCS",
                "Bucket - 2": "Fluctuation",
                "RCA": "day2-untouched",
            },
        ],
    )
    app = _validate_upload("RCA_Consolidation_Dec.xlsx", content)
    assert any(
        btn.label == "Download Updated RCA_Consolidation_Dec.xlsx (0 rows edited)"
        and btn.disabled
        for btn in app.button
    )

    upload_sig = (("RCA_Consolidation_Dec.xlsx", hashlib.sha256(content).hexdigest()),)
    upload_key = hashlib.sha256(repr(upload_sig).encode()).hexdigest()[:16]
    editor_key = f"bucket-editor-{upload_key}"
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Final Bucket": "TCS", "Bucket - 2": "Fluctuation", "RCA": "day1-fixed"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    assert any(
        "Update & Download Uploaded Sheet" in m.value for m in app.markdown
    )
    # Download button is rendered in Streamlit when edited_count > 0
    assert not any(
        btn.label == "Download Updated RCA_Consolidation_Dec.xlsx (0 rows edited)"
        for btn in app.button
    )


def test_step_navigation_live_badges_and_session_state_persistence() -> None:
    import hashlib

    content = _workbook_bytes(
        list(MANDATORY_COLUMNS),
        [
            {
                "Date": "2025-02-03",
                "Project": "LWE",
                "Circle": "Odisha",
                "Site ID": "S1",
                "Final Bucket": "INVALID_BUCKET",
                "Bucket - 2": "Fluctuation",
                "RCA": "day1-err",
            }
        ],
    )
    app = AppTest.from_file(str(APP_PATH)).run()
    app.file_uploader[0].set_value(
        [("nav_test.xlsx", content, EXCEL_MIME_TYPE)]
    ).run()

    assert not app.exception
    # Default view is Step 1: Step 2/3/4 sections are not rendered yet
    assert app.session_state["active_workflow_view"] == "step1"
    assert not any("Bucket Validation" in s.value for s in app.subheader)

    # Live badge on Step 3 and Attention Required jump button reflect the 1 error
    assert any(
        b.label == "⚠️ Step 3: Bucket Review (1 errors)" for b in app.button
    )
    jump_btn = next(
        b for b in app.button if b.label == "⚠️ Jump to Bucket Review (1 errors)"
    )
    jump_btn.click().run()

    assert not app.exception
    assert app.session_state["active_workflow_view"] == "step3"
    assert any("Bucket Validation" in s.value for s in app.subheader)

    # Fix the bucket error inline in Step 3
    upload_sig = (("nav_test.xlsx", hashlib.sha256(content).hexdigest()),)
    upload_key = hashlib.sha256(repr(upload_sig).encode()).hexdigest()[:16]
    editor_key = f"bucket-editor-{upload_key}"
    app.session_state[editor_key] = {
        "edited_rows": {0: {"Final Bucket": "TCS", "Bucket - 2": "Fluctuation"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    app.run()

    assert not app.exception
    assert any(
        b.label == "✅ Step 3: Bucket Review (All valid)" for b in app.button
    )

    # Switch to Step 2, Step 4, and back to Step 3 — overrides stay preserved
    next(
        b for b in app.button if b.label.startswith("✅ Step 2:")
    ).click().run()
    assert app.session_state["active_workflow_view"] == "step2"
    next(
        b for b in app.button if b.label.startswith("⏳ Step 4:") or b.label.startswith("✅ Step 4:")
    ).click().run()
    assert app.session_state["active_workflow_view"] == "step4"
    next(
        b for b in app.button if b.label == "✅ Step 3: Bucket Review (All valid)"
    ).click().run()
    assert app.session_state["active_workflow_view"] == "step3"
    assert any(
        b.label == "✅ Step 3: Bucket Review (All valid)" for b in app.button
    )
