"""课件提纲：树形节点 + Markdown 编辑/预览；不生成或导出 PPT。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shared.models import ContentType, SaveDraftRequest
from frontend.pages.base import BasePage
from frontend.widgets import DraftAutoSaver, MarkdownEditor


class OutlinePage(BasePage):
    page_id = "builtin.outline"
    page_title = "课件提纲"

    def build_ui(self) -> None:
        layout = self._root_layout
        self.content_id = None

        note = QLabel("本产品只保存和预览课件提纲，不生成或导出 PPT/PPTX。")
        note.setWordWrap(True)
        layout.addWidget(note)

        splitter = QSplitter(self)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("提纲结构")
        left_layout.addWidget(self.tree, 1)
        tree_buttons = QHBoxLayout()
        self.add_button = QPushButton("新增节点")
        self.remove_button = QPushButton("删除节点")
        self.up_button = QPushButton("上移")
        self.down_button = QPushButton("下移")
        for b in (self.add_button, self.remove_button, self.up_button, self.down_button):
            tree_buttons.addWidget(b)
        left_layout.addLayout(tree_buttons)

        self.editor = MarkdownEditor(self)
        splitter.addWidget(left)
        splitter.addWidget(self.editor)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        self.save_version_button = QPushButton("保存版本")
        self.autosave_label = QLabel("")
        bottom.addWidget(self.save_version_button)
        bottom.addStretch(1)
        bottom.addWidget(self.autosave_label)
        layout.addLayout(bottom)

        self.autosaver = DraftAutoSaver(self._save_draft)
        self.add_button.clicked.connect(self._on_add_node)
        self.remove_button.clicked.connect(self._on_remove_node)
        self.up_button.clicked.connect(lambda: self._move_node(-1))
        self.down_button.clicked.connect(lambda: self._move_node(1))
        self.tree.currentItemChanged.connect(self._on_current_changed)
        self.editor.content_changed.connect(self._on_editor_changed)
        self.save_version_button.clicked.connect(self._on_save_version)

        root = QTreeWidgetItem(["函数第一课"])
        root.setData(0, 1, "")
        self.tree.addTopLevelItem(root)
        self.tree.setCurrentItem(root)
        self.tree.expandAll()

    # ---- 节点操作 ----

    def _on_add_node(self) -> None:
        current = self.tree.currentItem() or self.tree.topLevelItem(0)
        node = QTreeWidgetItem(["新节点"])
        node.setData(0, 1, "")
        current.addChild(node)
        self.tree.expandItem(current)
        self.tree.setCurrentItem(node)
        self.autosaver.schedule()

    def _on_remove_node(self) -> None:
        current = self.tree.currentItem()
        if current is None or current.parent() is None and self.tree.indexOfTopLevelItem(current) == 0:
            QMessageBox.information(self, "不能删除", "根节点不能删除。")
            return
        parent = current.parent()
        if parent is not None:
            parent.removeChild(current)
        else:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(current))
        self.autosaver.schedule()

    def _move_node(self, delta: int) -> None:
        current = self.tree.currentItem()
        if current is None:
            return
        parent = current.parent()
        if parent is None:
            index = self.tree.indexOfTopLevelItem(current)
            new_index = index + delta
            if 0 <= new_index < self.tree.topLevelItemCount():
                self.tree.takeTopLevelItem(index)
                self.tree.insertTopLevelItem(new_index, current)
        else:
            index = parent.indexOfChild(current)
            new_index = index + delta
            if 0 <= new_index < parent.childCount():
                parent.takeChild(index)
                parent.insertChild(new_index, current)
        self.tree.setCurrentItem(current)
        self.autosaver.schedule()

    def _on_current_changed(self, current: QTreeWidgetItem | None,
                            previous: QTreeWidgetItem | None) -> None:
        if previous is not None:
            previous.setData(0, 1, self.editor.markdown())
        if current is not None:
            self.editor.set_markdown(current.data(0, 1) or "")

    def _on_editor_changed(self, text: str) -> None:
        current = self.tree.currentItem()
        if current is not None:
            current.setData(0, 1, text)
        self.autosave_label.setText("编辑中…")
        self.autosaver.schedule()

    # ---- 保存 ----

    def _serialize_tree(self) -> list[dict]:
        def node_to_dict(item: QTreeWidgetItem) -> dict:
            return {
                "title": item.text(0),
                "markdown": item.data(0, 1) or "",
                "children": [node_to_dict(item.child(i)) for i in range(item.childCount())],
            }
        return [node_to_dict(self.tree.topLevelItem(i))
                for i in range(self.tree.topLevelItemCount())]

    def _save_draft(self) -> None:
        content = self.services.contents.save_draft(SaveDraftRequest(
            content_id=self.content_id,
            content_type=ContentType.OUTLINE,
            title="课件提纲",
            body={"tree": self._serialize_tree()},
        ))
        self.content_id = content.content_id
        self.autosaver.mark_saved()
        self.autosave_label.setText("草稿已自动保存")

    def _on_save_version(self) -> None:
        self.autosaver.flush()
        if self.content_id is None:
            self._save_draft()
        content = self.services.contents.publish_version(self.content_id)
        self.autosave_label.setText(f"已保存正式版本 v{content.version}")
