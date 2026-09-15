"""无宏 Word 导出。"""

from __future__ import annotations

import html
import zipfile
from pathlib import Path
from typing import Any

from shared.enums import ErrorCode, TaskKind
from shared.models import ContentType, ContextSnapshot, WordExportRequest

from backend.errors import BackendServiceError, make_error, validation


class WordExporter:
    def __init__(self, task_service, content_getter, course_getter, template_dir: Path, *, read_only: bool = False) -> None:
        self._tasks = task_service
        self._get_content = content_getter
        self._get_course = course_getter
        self._template_dir = template_dir
        self.read_only = read_only

    def submit(self, request: WordExportRequest, context: ContextSnapshot):
        if Path(request.output_path).suffix.lower() != ".docx":
            raise validation("Word 导出目标必须是 .docx 文件。")
        if Path(request.output_path).exists():
            raise BackendServiceError(make_error(ErrorCode.CONFLICT, "目标文件已存在，请选择另一个导出路径。"))
        content = self._get_content(request.content_id)
        if content is None:
            raise BackendServiceError(make_error(ErrorCode.NOT_FOUND, "未找到要导出的内容。"))
        template = Path(request.template_path) if request.template_path else self._default_template(content.content_type)
        if template.suffix.lower() in {".docm", ".dotm"}:
            raise validation("不支持带宏的 Word 模板。")
        if not template.exists():
            raise BackendServiceError(make_error(ErrorCode.NOT_FOUND, "Word 模板不存在。", {"path": str(template)}))
        output = Path(request.output_path)

        def runner(_cancel_event):
            output.parent.mkdir(parents=True, exist_ok=True)
            values = self._context(content, context, request.include_privacy_fields)
            self._render(template, output, values)
            return str(output)

        return self._tasks.submit(TaskKind.EXPORT, "导出 Word 文档", runner, context=context, total=1)

    def _default_template(self, content_type: ContentType | str) -> Path:
        mapping = {
            ContentType.LESSON_PLAN.value: "lesson_plan.docx",
            ContentType.KNOWLEDGE_MAP.value: "knowledge_map.docx",
            ContentType.OUTLINE.value: "lesson_plan.docx",
        }
        return self._template_dir / mapping.get(str(content_type), "lesson_plan.docx")

    def _context(self, content, context: ContextSnapshot, include_privacy_fields: bool) -> dict[str, Any]:
        course = self._get_course(content.course_id)
        body = content.body if isinstance(content.body, dict) else {}
        course_title = course.title if course else content.course_id
        values = {
            "课程名": course_title,
            "章节名": body.get("chapter", body.get("章节", "")),
            "课时": body.get("hours", body.get("课时", "")),
            "授课对象": body.get("audience", body.get("授课对象", "")),
            "日期": body.get("date", ""),
            "班级": body.get("class", "") if include_privacy_fields else "",
            "教学目标": body.get("objectives", body.get("教学目标", body.get("markdown", ""))),
            "教学重点": body.get("重点", body.get("teaching_focus", "")),
            "教学难点": body.get("难点", body.get("teaching_difficulty", "")),
            "教学准备": body.get("准备", body.get("preparation", "")),
            "教学过程": body.get("过程", body.get("process", body.get("markdown", ""))),
            "课堂练习": body.get("练习", body.get("practice", "")),
            "课后作业": body.get("作业", body.get("homework", "")),
            "教学反思": body.get("反思", body.get("reflection", "")),
            "知识结构": body.get("tree", body.get("structure", "")),
            "核心概念": body.get("definition", body.get("concepts", "")),
            "关键关系": body.get("relations", ""),
            "易错点": body.get("pitfalls", ""),
            "课堂提示": body.get("tips", ""),
        }
        # docxtpl 对列表/字典能做重复区块渲染；简单模板字段统一转文本，
        # 避免导出时把 Python repr 当作用户可读内容。
        return {key: self._value_text(value) for key, value in values.items()}

    @staticmethod
    def _value_text(value: Any) -> str:
        if isinstance(value, list):
            return "\n".join(WordExporter._value_text(item) for item in value)
        if isinstance(value, dict):
            return "\n".join(f"{key}：{WordExporter._value_text(item)}" for key, item in value.items())
        return "" if value is None else str(value)

    @staticmethod
    def _render(template: Path, output: Path, values: dict[str, Any]) -> None:
        try:
            from docxtpl import DocxTemplate
            document = DocxTemplate(str(template))
            document.render(values)
            document.save(str(output))
            return
        except ImportError:
            # 开发环境没有可选导出依赖时仍提供无宏、可打开的最小渲染路径；
            # 发布环境由 pyproject 的 backend extra 安装 docxtpl。
            pass
        with zipfile.ZipFile(template, "r") as source, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
            for info in source.infolist():
                data = source.read(info.filename)
                if info.filename.endswith(".xml"):
                    text = data.decode("utf-8")
                    for key, value in values.items():
                        escaped = html.escape(value, quote=False)
                        text = text.replace("{{" + key + "}}", escaped).replace("{" + key + "}", escaped)
                    data = text.encode("utf-8")
                target.writestr(info, data)
