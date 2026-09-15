from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from backend.exports.excel import escape_excel_formula
from shared.enums import TaskState
from shared.models import ContentType, ExcelExportRequest, SaveDraftRequest, WordExportRequest


@pytest.mark.parametrize("value", ["=1+1", "+cmd", "-2", "@SUM(A1:A2)"])
def test_excel_formula_injection_is_escaped(value):
    assert escape_excel_formula(value).startswith("'")


def test_word_export_does_not_overwrite_template_or_existing_output(services, tmp_path: Path):
    content = services.contents.save_draft(SaveDraftRequest(content_type=ContentType.LESSON_PLAN, title="函数教案", body={"audience": "大一", "hours": "2", "objectives": "理解函数", "markdown": "教学过程"}))
    template = services.paths.templates / "lesson_plan.docx"
    before = template.read_bytes()
    output = tmp_path / "lesson.docx"
    handle = services.contents.export_word(WordExportRequest(content_id=content.content_id, output_path=str(output)))
    task = services.tasks.get(handle.task_id)
    assert task.state is TaskState.SUCCEEDED
    assert output.exists() and zipfile.is_zipfile(output)
    assert template.read_bytes() == before
    with pytest.raises(Exception):
        services.contents.export_word(WordExportRequest(content_id=content.content_id, output_path=str(output)))


def test_excel_export_has_required_sheets_formula_and_no_raw_answers(services, tmp_path: Path):
    demo = services.projects.load_demo_project()
    cls = services.projects.list_classes(demo.id)[0]
    from shared.models import SetContextRequest
    services.projects.set_context(SetContextRequest(project_id=demo.id, course_id="python-functions-101", class_id=cls.id))
    output = tmp_path / "grades.xlsx"
    handle = services.exports.export_excel(ExcelExportRequest(class_id=cls.id, output_path=str(output)))
    assert services.tasks.get(handle.task_id).state is TaskState.SUCCEEDED
    assert output.exists() and zipfile.is_zipfile(output)
    from openpyxl import load_workbook
    workbook = load_workbook(output, data_only=False)
    assert set(["班级统计", "成绩", "知识点", "建议", "趋势图"]) <= set(workbook.sheetnames)
    formulas = [cell.value for row in workbook["班级统计"].iter_rows() for cell in row if isinstance(cell.value, str) and cell.value.startswith("=")]
    assert formulas
    all_values = " ".join(str(cell.value or "") for sheet in workbook for row in sheet.iter_rows() for cell in row)
    assert "[演示作答]" not in all_values
    assert "演示机器初评" not in all_values
    workbook.close()
