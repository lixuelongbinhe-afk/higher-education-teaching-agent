"""插件相关模型"""

from typing import Any
from uuid import UUID

from pydantic import Field

from shared.enums import PluginState, ExtensionPoint
from shared.models.base import BaseDTO, TimestampMixin


class PluginManifest(BaseDTO):
    """插件清单"""

    schema_version: str = Field(description="清单 Schema 版本")
    id: str = Field(description="插件 ID")
    name: str = Field(description="插件名称")
    version: str = Field(description="插件版本")
    entrypoint: str = Field(description="入口模块:函数")
    api_version: str = Field(description="API 版本")
    builtin: bool = Field(default=False, description="是否内置")
    supported_courses: list[str] = Field(default_factory=list, description="支持的课程 ID")
    extension_points: list[ExtensionPoint] = Field(description="扩展点")
    permissions: list[str] = Field(default_factory=list, description="权限")
    dependencies: list[str] = Field(default_factory=list, description="依赖")
    description: str = Field(description="描述")


class PluginRecord(BaseDTO, TimestampMixin):
    """插件记录"""

    id: UUID = Field(description="记录 ID")
    plugin_id: str = Field(description="插件 ID（来自清单）")
    manifest: PluginManifest = Field(description="清单")
    state: PluginState = Field(description="插件状态")
    install_path: str = Field(description="安装路径")
    error_message: str | None = Field(default=None, description="错误消息")


class PluginSummary(BaseDTO):
    """插件摘要"""

    plugin_id: str = Field(description="插件 ID")
    name: str = Field(description="插件名称")
    version: str = Field(description="版本")
    state: PluginState = Field(description="状态")
    builtin: bool = Field(description="是否内置")
    supported_courses: list[str] = Field(description="支持的课程")


__all__ = [
    "PluginManifest",
    "PluginRecord",
    "PluginSummary",
]
