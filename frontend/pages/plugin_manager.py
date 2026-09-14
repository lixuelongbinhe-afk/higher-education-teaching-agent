"""插件管理：清单、权限、健康状态、启停和手动 ZIP 安装。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from shared.enums import PluginState
from frontend.pages.base import BasePage

STATE_LABELS = {
    PluginState.BUILT_IN: "内置",
    PluginState.INSTALLED: "已安装",
    PluginState.ENABLED: "已启用",
    PluginState.DISABLED: "已停用",
    PluginState.ERROR: "异常",
    PluginState.UPGRADING: "升级中",
}


class PluginManagerPage(BasePage):
    page_id = "plugin-manager"
    page_title = "插件管理"

    def build_ui(self) -> None:
        layout = self._root_layout

        top_row = QHBoxLayout()
        hint = QLabel("第三方插件采用可信安装模式，仅安装来源可信的本地 ZIP；"
                      "安装前请核对权限。")
        hint.setWordWrap(True)
        top_row.addWidget(hint, 1)
        self.install_button = QPushButton("安装本地 ZIP…")
        top_row.addWidget(self.install_button)
        layout.addLayout(top_row)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["名称", "ID", "版本", "API", "支持课程", "权限", "状态"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.enable_button = QPushButton("启用")
        self.disable_button = QPushButton("停用")
        self.retry_button = QPushButton("重试加载")
        bottom.addWidget(self.enable_button)
        bottom.addWidget(self.disable_button)
        bottom.addWidget(self.retry_button)
        bottom.addStretch(1)
        layout.addLayout(bottom)

        self.install_button.clicked.connect(self._on_install)
        self.enable_button.clicked.connect(lambda: self._set_enabled(True))
        self.disable_button.clicked.connect(lambda: self._set_enabled(False))
        self.retry_button.clicked.connect(self.reload)
        self.reload()

    def reload(self) -> None:
        records = self.services.plugins.list_plugins()
        self.table.setRowCount(len(records))
        for row, record in enumerate(records):
            m = record.manifest
            courses = "、".join(m.supported_courses) if m.supported_courses else "全部课程"
            values = [
                m.name, m.id, m.version, m.api_version,
                courses, "、".join(m.permissions) or "无",
                STATE_LABELS.get(record.state, record.state.value),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(record.error_message if record.state == PluginState.ERROR
                                else m.description)
                item.setData(256, m.id)
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()

    def _selected_plugin_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(256) if item else None

    def _set_enabled(self, enabled: bool) -> None:
        plugin_id = self._selected_plugin_id()
        if plugin_id is None:
            return
        self.services.plugins.set_enabled(plugin_id, enabled)
        self.reload()

    def _on_install(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择插件 ZIP", "", "插件包 (*.zip)")
        if not path:
            return
        from pathlib import Path
        handle = self.services.plugins.install_local(Path(path))
        QMessageBox.information(
            self, "安装任务已创建",
            f"插件安装任务已进入任务中心（任务 {str(handle.task_id)[:8]}）。"
            "安装前宿主会校验清单、权限和路径安全；C 语言扩展安装后仅在 C 课程显示入口。")
