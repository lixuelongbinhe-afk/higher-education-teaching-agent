"""左侧动态导航：宿主页面 + 插件页面（按课程过滤、按启停显示）。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from frontend.pages.builtin_pages import PageContribution


class NavigationPanel(QScrollArea):
    """动态导航。页面条目按 order 排序；课程不匹配或插件停用时隐藏。"""

    page_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("navigationPanel")
        self.setWidgetResizable(True)
        self.setMinimumWidth(180)

        container = QWidget()
        self._layout = QVBoxLayout(container)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._layout.setSpacing(2)
        self._header = QLabel("页面")
        self._layout.addWidget(self._header)
        self._button_group = QButtonGroup(self)
        self._button_group.setExclusive(True)
        self._buttons: dict[str, QToolButton] = {}
        self._layout.addStretch(1)
        self.setWidget(container)

    def set_pages(self, contributions: list[PageContribution]) -> None:
        # 清除旧按钮（保留 header 和 stretch）。
        # 立即从布局移除并脱离父对象，避免 offscreen/批量刷新时旧按钮短暂残留。
        for button in self._buttons.values():
            self._button_group.removeButton(button)
            self._layout.removeWidget(button)
            button.hide()
            button.setParent(None)
            button.deleteLater()
        self._buttons.clear()
        for contribution in sorted(contributions, key=lambda c: c.order):
            button = QToolButton()
            button.setText(contribution.title)
            button.setCheckable(True)
            button.setToolTip(contribution.title)
            page_id = contribution.page_id
            button.clicked.connect(lambda _c=False, pid=page_id: self.page_selected.emit(pid))
            self._button_group.addButton(button)
            self._buttons[page_id] = button
            self._layout.insertWidget(self._layout.count() - 1, button)

    def select_page(self, page_id: str) -> None:
        button = self._buttons.get(page_id)
        if button is not None:
            button.setChecked(True)

    def visible_page_ids(self) -> list[str]:
        return list(self._buttons.keys())
