"""CSV/XLSX/Python ZIP 预览解析器。

解析阶段只产生共享 ``ImportPreview``，不写业务表、不修改原文件。
"""

from __future__ import annotations

import csv
import io
import os
import re
import zipfile
from pathlib import Path, PurePosixPath
from uuid import uuid4

from shared.models import ImportPreview, ImportPreviewRow, ImportRowIssue

from backend.errors import BackendServiceError, make_error
from shared.enums import ErrorCode

MAX_FILE_SIZE = 100 * 1024 * 1024
MAX_CODE_SIZE = 2 * 1024 * 1024
REQUIRED_SUBMISSION_FIELDS = ("assignment_id", "student_id", "question_id", "answer")


def _failed(kind: str, message: str, *, field: str | None = None) -> ImportPreview:
    return ImportPreview(
        preview_id=uuid4(),
        kind=kind,
        issues=[ImportRowIssue(row=0, field=field, level="error", message=message)],
    )


def _check_file(path: Path, *, max_size: int = MAX_FILE_SIZE) -> ImportPreview | None:
    if not path.exists() or not path.is_file():
        return _failed("file", "文件不存在或不是普通文件。")
    try:
        size = path.stat().st_size
    except OSError:
        return _failed("file", "无法读取文件信息。")
    if size > max_size:
        return _failed("file", f"文件超过 {max_size // (1024 * 1024)} MB 限制。")
    return None


def detect_encoding(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        try:
            data.decode("gb18030")
            return "gb18030"
        except UnicodeDecodeError:
            return "utf-8"


def detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        counts = {delimiter: sample.count(delimiter) for delimiter in (",", ";", "\t")}
        return max(counts, key=counts.get)


def parse_csv(path: Path, kind: str = "submissions") -> ImportPreview:
    invalid = _check_file(path)
    if invalid:
        invalid.kind = kind
        return invalid
    try:
        data = path.read_bytes()
        text = data.decode(detect_encoding(data))
        reader = csv.DictReader(io.StringIO(text), delimiter=detect_delimiter(text[:8192]))
        headers = [str(h or "").strip().lstrip("\ufeff") for h in (reader.fieldnames or [])]
        alias = {
            "作业ID": "assignment_id", "作业编号": "assignment_id",
            "学号": "student_id", "学生ID": "student_id",
            "姓名": "display_name", "学生姓名": "display_name",
            "题目ID": "question_id", "题号": "question_id",
            "答案": "answer", "提交时间": "submitted_at",
        }
        normalized_headers = [alias.get(h, h) for h in headers]
        missing = [field for field in REQUIRED_SUBMISSION_FIELDS if field not in normalized_headers] if kind == "submissions" else []
        if kind == "students":
            missing = [field for field in ("student_id", "display_name") if field not in normalized_headers]
        issues: list[ImportRowIssue] = []
        if missing:
            issues.append(ImportRowIssue(row=1, field=missing[0], level="error", message=f"缺少必需列：{', '.join(missing)}。"))
        rows: list[ImportPreviewRow] = []
        seen: set[tuple[str, str, str]] = set()
        for number, raw in enumerate(reader, start=2):
            values = {}
            for original, value in raw.items():
                key = alias.get(str(original or "").strip().lstrip("\ufeff"), str(original or "").strip())
                values[key] = (value or "").strip()
            rows.append(ImportPreviewRow(row=number, values=values))
            if kind == "submissions":
                key = (values.get("assignment_id", ""), values.get("student_id", ""), values.get("question_id", ""))
                if not all(key):
                    issues.append(ImportRowIssue(row=number, field="student_id", level="error", message="作业 ID、学号和题目 ID 不能为空。"))
                elif key in seen:
                    issues.append(ImportRowIssue(row=number, field="student_id", level="warning", message="检测到重复提交，将按作业提交策略保留。"))
                seen.add(key)
            elif kind == "students":
                student_id = values.get("student_id", "")
                if not student_id:
                    issues.append(ImportRowIssue(row=number, field="student_id", level="error", message="学号不能为空。"))
                elif ("", student_id, "") in seen:
                    issues.append(ImportRowIssue(row=number, field="student_id", level="error", message="学号重复。"))
                seen.add(("", student_id, ""))
        return ImportPreview(preview_id=uuid4(), kind=kind, rows=rows, issues=issues)
    except (OSError, UnicodeError, csv.Error) as exc:
        return _failed(kind, f"文件解析失败：{type(exc).__name__}。")


def parse_xlsx(path: Path, kind: str = "submissions", sheet_name: str | None = None) -> ImportPreview:
    invalid = _check_file(path)
    if invalid:
        invalid.kind = kind
        return invalid
    try:
        from openpyxl import load_workbook
    except ImportError:
        return _failed(kind, "当前运行环境缺少 XLSX 解析依赖。")
    try:
        workbook = load_workbook(path, read_only=True, data_only=False)
        sheet = workbook[sheet_name] if sheet_name and sheet_name in workbook.sheetnames else workbook.active
        values = list(sheet.iter_rows(values_only=True))
        if not values:
            return _failed(kind, "工作表为空。")
        headers = [str(value or "").strip() for value in values[0]]
        alias = {"作业ID": "assignment_id", "学号": "student_id", "学生ID": "student_id", "姓名": "display_name", "学生姓名": "display_name", "题目ID": "question_id", "题号": "question_id", "答案": "answer", "提交时间": "submitted_at"}
        normalized = [alias.get(header, header) for header in headers]
        issues: list[ImportRowIssue] = []
        missing = [field for field in REQUIRED_SUBMISSION_FIELDS if field not in normalized] if kind == "submissions" else []
        if kind == "students":
            missing = [field for field in ("student_id", "display_name") if field not in normalized]
        if missing:
            issues.append(ImportRowIssue(row=1, field=missing[0], level="error", message=f"缺少必需列：{', '.join(missing)}。"))
        rows: list[ImportPreviewRow] = []
        seen: set[tuple[str, str, str]] = set()
        for number, raw in enumerate(values[1:], start=2):
            row_values = {normalized[index]: "" if index >= len(raw) or raw[index] is None else str(raw[index]).strip() for index in range(len(normalized))}
            rows.append(ImportPreviewRow(row=number, values=row_values))
            if kind == "submissions":
                key = (row_values.get("assignment_id", ""), row_values.get("student_id", ""), row_values.get("question_id", ""))
                if not all(key):
                    issues.append(ImportRowIssue(row=number, field="student_id", level="error", message="作业 ID、学号和题目 ID 不能为空。"))
                elif key in seen:
                    issues.append(ImportRowIssue(row=number, field="student_id", level="warning", message="检测到重复提交，将按作业提交策略保留。"))
                seen.add(key)
            elif kind == "students":
                student_id = row_values.get("student_id", "")
                if not student_id:
                    issues.append(ImportRowIssue(row=number, field="student_id", level="error", message="学号不能为空。"))
                elif ("", student_id, "") in seen:
                    issues.append(ImportRowIssue(row=number, field="student_id", level="error", message="学号重复。"))
                seen.add(("", student_id, ""))
        workbook.close()
        return ImportPreview(preview_id=uuid4(), kind=kind, rows=rows, issues=issues)
    except Exception as exc:  # noqa: BLE001 - 转为稳定导入结果
        return _failed(kind, f"工作表解析失败：{type(exc).__name__}。")


def _safe_zip_member(name: str) -> bool:
    path = PurePosixPath(name)
    return bool(name) and not path.is_absolute() and ".." not in path.parts and "\\" not in name


def validate_zip_members(archive: zipfile.ZipFile, *, allow_python: bool = True) -> list[str]:
    errors: list[str] = []
    total_uncompressed = 0
    for info in archive.infolist():
        total_uncompressed += info.file_size
        if total_uncompressed > MAX_FILE_SIZE:
            errors.append("ZIP 解压后内容超过 100 MB 限制。")
            break
        if not _safe_zip_member(info.filename):
            errors.append(f"路径不安全：{info.filename}")
            continue
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            errors.append(f"不允许符号链接：{info.filename}")
        suffix = Path(info.filename).suffix.lower()
        if not allow_python and suffix in {".py", ".exe", ".dll", ".bat", ".cmd", ".ps1"}:
            errors.append(f"课程包不允许代码或脚本：{info.filename}")
    return errors


def parse_python_zip(path: Path, kind: str = "python_submissions") -> ImportPreview:
    invalid = _check_file(path, max_size=MAX_FILE_SIZE)
    if invalid:
        invalid.kind = kind
        return invalid
    rows: list[ImportPreviewRow] = []
    issues: list[ImportRowIssue] = []
    try:
        with zipfile.ZipFile(path) as archive:
            issues.extend(ImportRowIssue(row=0, field="path", level="error", message=message) for message in validate_zip_members(archive))
            if issues:
                return ImportPreview(preview_id=uuid4(), kind=kind, issues=issues)
            for number, info in enumerate(archive.infolist(), start=1):
                if info.is_dir():
                    continue
                if not info.filename.lower().endswith(".py"):
                    issues.append(ImportRowIssue(row=number, field="file", level="error", message="Python 作答 ZIP 只接受 .py 文件。"))
                    continue
                if info.file_size > MAX_CODE_SIZE:
                    issues.append(ImportRowIssue(row=number, field="file", level="error", message="单个 Python 文件超过 2 MB 限制。"))
                    continue
                content = archive.read(info)
                try:
                    source = content.decode("utf-8")
                except UnicodeDecodeError:
                    issues.append(ImportRowIssue(row=number, field="file", level="error", message="Python 文件必须使用 UTF-8 编码。"))
                    continue
                student_id = Path(info.filename).stem
                rows.append(ImportPreviewRow(row=number, values={"student_id": student_id, "source_file": info.filename, "answer": source}))
    except (OSError, zipfile.BadZipFile) as exc:
        return _failed(kind, f"ZIP 无法解析：{type(exc).__name__}。")
    return ImportPreview(preview_id=uuid4(), kind=kind, rows=rows, issues=issues)


def parse_import_source(source: Path | str, kind: str) -> ImportPreview:
    path = Path(source)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return parse_csv(path, kind)
    if suffix in {".xlsx", ".xlsm"}:
        if suffix == ".xlsm":
            return _failed(kind, "不允许导入带宏的 Excel 文件。")
        return parse_xlsx(path, kind)
    if suffix == ".zip":
        return parse_python_zip(path, kind)
    return _failed(kind, "不支持的导入文件类型。")
