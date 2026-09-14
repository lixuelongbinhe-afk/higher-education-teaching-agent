"""页面基类：统一的上下文、AI 可用性和异常处理。"""

from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QWidget

from frontend.state import AppState
from frontend.widgets import Banner


class BasePage(QWidget):
    """所有宿主页面的基类。

    子类实现 build_ui() 和可选的 on_context_changed()。
    页面不直接改 AppState；通过 services 读取业务数据。
    """

    page_id: str = "base"
    page_title: str = "页面"

    def __init__(self, app_state: AppState, services,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app_state = app_state
        self.services = services
        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(12, 12, 12, 12)
        self.banner = Banner("error", self)
        self._root_layout.addWidget(self.banner)
        self.build_ui()

    def build_ui(self) -> None:  # pragma: no cover - 由子类实现
        raise NotImplementedError

    def on_context_changed(self) -> None:
        """上下文变化后刷新页面数据；默认不做事。"""

    def show_error(self, message: str) -> None:
        self.banner.show_message(message)

    def ai_disabled_reason(self) -> str | None:
        """AI 不可用时返回禁用原因，可用时返回 None。"""
        status = self.app_state.api_status
        if status.status.value == "available":
            return None
        return status.message or "AI 未配置或不可用，请先在模型设置中完成配置。"

    def set_ai_action_enabled(self, widget, enabled: bool, reason: str | None = None) -> None:
        widget.setEnabled(enabled)
        widget.setToolTip("" if enabled else (reason or "AI 功能不可用"))
