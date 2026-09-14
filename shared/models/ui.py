"""UI 偏好与前端状态相关模型（frontend-handoff 5.1）。"""

from __future__ import annotations

from pydantic import Field

from shared.models.common import SharedModel


class UiPreferences(SharedModel):
    """窗口与页面偏好；不含业务数据。"""

    window_geometry: str | None = None  # base64 编码的 QByteArray
    last_page_id: str = "workbench"
    navigation_width: int = 220
    autosave_interval_ms: int = 1000
    privacy_confirmed_tasks: list[str] = Field(default_factory=list)
