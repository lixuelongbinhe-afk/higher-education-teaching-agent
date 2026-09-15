from __future__ import annotations

import csv
import zipfile
from pathlib import Path

from backend.imports.course_package import preview_course_package
from backend.imports.parsers import parse_csv, parse_python_zip


def test_csv_supports_gbk_and_semicolon_and_preserves_duplicate_submissions(tmp_path: Path):
    path = tmp_path / "answers.csv"
    text = "assignment_id;student_id;question_id;answer\na;S001;q;A\na;S001;q;B\n"
    path.write_bytes(text.encode("gbk"))
    preview = parse_csv(path, "submissions")
    assert len(preview.rows) == 2
    assert preview.error_count == 0
    assert preview.warning_count == 1


def test_student_import_duplicate_id_blocks_confirmation(tmp_path: Path):
    path = tmp_path / "students.csv"
    path.write_text("学号,姓名\nS001,学生1\nS001,学生2\n", encoding="utf-8-sig")
    preview = parse_csv(path, "students")
    assert not preview.can_confirm
    assert any("重复" in issue.message for issue in preview.issues)


def test_python_zip_rejects_traversal_and_non_python(tmp_path: Path):
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../escape.py", "print(1)")
        archive.writestr("answer.txt", "no")
    preview = parse_python_zip(path)
    assert not preview.can_confirm
    assert any("路径不安全" in issue.message for issue in preview.issues)


def test_course_package_is_pure_data_and_validates_schema(tmp_path: Path):
    course = tmp_path / "course"
    course.mkdir()
    (course / "course.json").write_text('{"course_id":"demo-course","version":"1.0.0","title":"演示课程","builtin":false}', encoding="utf-8")
    good = preview_course_package(course)
    assert good.can_confirm and len(good.rows) == 1
    (course / "install.py").write_text("print('bad')", encoding="utf-8")
    bad = preview_course_package(course)
    assert not bad.can_confirm
    assert any("代码" in issue.message for issue in bad.issues)
