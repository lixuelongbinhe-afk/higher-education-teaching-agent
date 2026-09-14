"""导入预览组件：选择 → 解析 → 可编辑预览 → 校验 → 确认/取消。

错误阻止确认；警告需明确展示；原始文件不修改。
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shared.models import ImportPreview


class ImportPreviewWidget(QWidget):
    """通用导入预览表格；确认仅在无错误时可用。"""

    confirm_requested = Signal()
    cancel_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.summary_label = QLabel("尚未加载导入文件。")
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        self.table = QTableWidget(0, 0)
        layout.addWidget(self.table, 1)

        self.issues_label = QLabel("")
        self.issues_label.setWordWrap(True)
        layout.addWidget(self.issues_label)

        from PySide6.QtWidgets import QHBoxLayout
        buttons = QHBoxLayout()
        self.confirm_button = QPushButton("确认导入")
        self.confirm_button.setProperty("variant", "primary")
        self.cancel_button = QPushButton("取消")
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.confirm_button)
        layout.addLayout(buttons)

        self.confirm_button.clicked.connect(self.confirm_requested)
        self.cancel_button.clicked.connect(self.cancel_requested)
        self._preview: ImportPreview | None = None

    def set_preview(self, preview: ImportPreview) -> None:
        self._preview = preview
        rows = preview.rows
        if rows:
            headers = list(rows[0].values.keys())
            self.table.setColumnCount(len(headers))
            self.table.setHorizontalHeaderLabels(headers)
            self.table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                for c, key in enumerate(headers):
                    self.table.setItem(r, c, QTableWidgetItem(str(row.values.get(key, ""))))
        else:
            self.table.setRowCount(0)
            self.table.setColumnCount(0)

        error_text = f"错误 {preview.error_count} 项，警告 {preview.warning_count} 项"
        self.summary_label.setText(
            f"解析完成：{len(rows)} 行，{error_text}。可直接在表格中修正后再确认。")
        if preview.issues:
            lines = [
                f"第 {i.row} 行{f'（{i.field}）' if i.field else ''}：{i.message}"
                for i in preview.issues[:20]
            ]
            self.issues_label.setText("\n".join(lines))
        else:
            self.issues_label.setText("")
        # 错误阻止确认
        self.confirm_button.setEnabled(preview.can_confirm)
        self.confirm_button.setToolTip(
            "" if preview.can_confirm else "存在错误，修正后才能确认导入。")

    def edited_rows(self) -> list[dict]:
        rows = []
        headers = [self.table.horizontalHeaderItem(c).text()
                   for c in range(self.table.columnCount())]
        for r in range(self.table.rowCount()):
            rows.append({h: (self.table.item(r, c).text() if self.table.item(r, c) else "")
                         for c, h in enumerate(headers)})
        return rows
