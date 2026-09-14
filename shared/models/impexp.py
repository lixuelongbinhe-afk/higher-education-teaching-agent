"""导入预览和 Excel 导出模型（架构第 12 节）。"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from shared.models.common import SharedModel


class ImportRowIssue(SharedModel):
    row: int
    field: str | None = None
    level: str = "error"  # error 阻止确认；warning 需明确展示
    message: str


class ImportPreviewRow(SharedModel):
    row: int
    values: dict = Field(default_factory=dict)
    editable: bool = True


class ImportPreview(SharedModel):
    """固定流程：选择 → 解析 → 可编辑预览 → 校验 → 确认/取消。"""

    preview_id: UUID
    kind: str
    rows: list[ImportPreviewRow] = Field(default_factory=list)
    issues: list[ImportRowIssue] = Field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "warning")

    @property
    def can_confirm(self) -> bool:
        return self.error_count == 0


class ImportResult(SharedModel):
    preview_id: UUID
    imported_count: int = 0
    message: str = ""


class ExcelExportRequest(SharedModel):
    assignment_id: UUID | None = None
    class_id: UUID | None = None
    output_path: str
    sheets: list[str] = Field(
        default_factory=lambda: ["班级统计", "成绩", "知识点", "建议", "趋势图"]
    )
    include_privacy_fields: bool = False
