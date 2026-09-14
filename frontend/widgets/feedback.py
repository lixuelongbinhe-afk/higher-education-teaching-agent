"""统一的错误、警告和空状态组件。"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from shared.models import ServiceError


class Banner(QWidget):
    """页面顶部横幅，kind 为 "error" 或 "warning"。"""

    def __init__(self, kind: str = "error", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("errorBanner" if kind == "error" else "warningBanner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        self.label = QLabel()
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 1)
        self.action_button = QPushButton()
        self.action_button.hide()
        layout.addWidget(self.action_button)
        self.hide()

    def show_message(self, text: str, action_text: str | None = None) -> None:
        self.label.setText(text)
        if action_text:
            self.action_button.setText(action_text)
            self.action_button.show()
        else:
            self.action_button.hide()
        self.show()

    def show_error(self, error: ServiceError, action_text: str | None = None) -> None:
        self.show_message(f"{error.message}（错误码：{error.code.value}）", action_text)


class EmptyState(QWidget):
    """空状态：说明 + 可执行下一步。"""

    def __init__(self, message: str, action_text: str | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        self.label = QLabel(message)
        self.label.setObjectName("emptyStateLabel")
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 1)
        self.action_button: QPushButton | None = None
        if action_text:
            self.action_button = QPushButton(action_text)
            layout.addWidget(self.action_button)
