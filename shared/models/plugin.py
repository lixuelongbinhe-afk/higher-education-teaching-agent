"""插件清单和宿主插件记录（契约第 8 节、plugin-api.md 第 3 节）。"""

from __future__ import annotations

from pydantic import Field

from shared.enums import ExtensionPoint, PluginState
from shared.models.common import SharedModel

#: 首版允许的权限名称；未知权限必须拒绝。
ALLOWED_PERMISSIONS: frozenset[str] = frozenset(
    {
        "course.read",
        "project.read",
        "content.read",
        "content.write",
        "llm.generate",
        "grading.read",
        "grading.write",
        "analytics.read",
        "storage.private",
        "file.read.selected",
        "export.write",
        "task.create",
    }
)


class PluginManifest(SharedModel):
    """plugin.json 的最小规范格式。宿主内部将 id 映射为 plugin_id。"""

    schema_version: str = "1.0"
    id: str
    name: str
    version: str
    entrypoint: str = "plugin:register"
    api_version: str = "1.0"
    builtin: bool = False
    supported_courses: list[str] = Field(default_factory=list)
    extension_points: list[ExtensionPoint] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    description: str = ""

    def supports_course(self, course_id: str | None) -> bool:
        """空 supported_courses 表示通用插件。"""
        if not self.supported_courses:
            return True
        return course_id is not None and course_id in self.supported_courses

    def unknown_permissions(self) -> list[str]:
        return [p for p in self.permissions if p not in ALLOWED_PERMISSIONS]


class PluginRecord(SharedModel):
    """宿主管理的插件安装/运行记录。"""

    plugin_id: str
    manifest: PluginManifest
    state: PluginState = PluginState.INSTALLED
    error_message: str | None = None
    author: str | None = None
