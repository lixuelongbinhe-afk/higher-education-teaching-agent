"""纯数据课程包安全预览与读取。"""

from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

from shared.models import Course, ImportPreview, ImportPreviewRow, ImportRowIssue

from backend.imports.parsers import MAX_FILE_SIZE, validate_zip_members


FORBIDDEN_SUFFIXES = {".py", ".pyc", ".exe", ".dll", ".so", ".bat", ".cmd", ".ps1", ".sh"}
FORBIDDEN_NAMES = {"setup.py", "setup.cfg", "pyproject.toml", "install.sh", "install.bat"}


def _read_package(source: Path) -> tuple[dict, list[ImportRowIssue]]:
    issues: list[ImportRowIssue] = []
    if source.is_dir():
        course_file = source / "course.json"
        if not course_file.exists():
            return {}, [ImportRowIssue(row=0, field="course.json", level="error", message="课程包缺少 course.json。")]
        try:
            payload = json.loads(course_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return {}, [ImportRowIssue(row=0, field="course.json", level="error", message="course.json 不是有效 UTF-8 JSON。")]
        for path in source.rglob("*"):
            if path.is_file() and (path.suffix.lower() in FORBIDDEN_SUFFIXES or path.name.lower() in FORBIDDEN_NAMES):
                issues.append(ImportRowIssue(row=0, field="file", level="error", message=f"课程包不允许包含代码/安装文件：{path.name}。"))
        return payload if isinstance(payload, dict) else {}, issues
    if source.suffix.lower() != ".zip":
        return {}, [ImportRowIssue(row=0, field="source", level="error", message="课程包必须是文件夹或 ZIP。")]
    try:
        with zipfile.ZipFile(source) as archive:
            issues.extend(ImportRowIssue(row=0, field="file", level="error", message=item) for item in validate_zip_members(archive, allow_python=False))
            names = [info.filename for info in archive.infolist()]
            course_names = [name for name in names if Path(name).name == "course.json"]
            if not course_names:
                issues.append(ImportRowIssue(row=0, field="course.json", level="error", message="课程包缺少 course.json。"))
                return {}, issues
            raw = archive.read(course_names[0])
            payload = json.loads(raw.decode("utf-8"))
            return payload if isinstance(payload, dict) else {}, issues
    except (OSError, zipfile.BadZipFile, UnicodeError, ValueError):
        return {}, issues + [ImportRowIssue(row=0, field="source", level="error", message="课程 ZIP 无法解析。")]


def preview_course_package(source: Path | str) -> ImportPreview:
    path = Path(source)
    if not path.exists():
        return ImportPreview(preview_id=uuid4(), kind="course", issues=[ImportRowIssue(row=0, level="error", message="课程包不存在。")])
    if path.is_file() and path.stat().st_size > MAX_FILE_SIZE:
        return ImportPreview(preview_id=uuid4(), kind="course", issues=[ImportRowIssue(row=0, level="error", message="课程包超过 100 MB 限制。")])
    payload, issues = _read_package(path)
    try:
        course = Course.model_validate(payload)
        if course.builtin:
            course = course.model_copy(update={"builtin": False})
        rows = [ImportPreviewRow(row=1, values=course.model_dump(mode="json"))]
    except Exception as exc:  # noqa: BLE001
        rows = []
        issues.append(ImportRowIssue(row=1, field="course.json", level="error", message=f"课程字段校验失败：{type(exc).__name__}。"))
    return ImportPreview(preview_id=uuid4(), kind="course", rows=rows, issues=issues)


def load_course_package(source: Path | str) -> dict:
    payload, issues = _read_package(Path(source))
    if issues:
        raise ValueError("课程包存在安全或格式错误")
    return Course.model_validate(payload).model_dump(mode="json")
