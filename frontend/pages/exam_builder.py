"""组卷出题：混合题型；确认后保存不可变题目快照。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from shared.enums import QuestionType
from shared.models import CreateAssignmentRequest, QuestionQuery
from frontend.pages.base import BasePage

QUESTION_TYPE_LABELS = {
    QuestionType.SINGLE_CHOICE: "单选",
    QuestionType.MULTIPLE_CHOICE: "多选",
    QuestionType.FILL_BLANK: "填空",
    QuestionType.SHORT_ANSWER: "简答",
    QuestionType.PYTHON_CODE: "Python 编程",
}


class ExamBuilderPage(BasePage):
    page_id = "builtin.exam-builder"
    page_title = "组卷出题"

    def build_ui(self) -> None:
        layout = self._root_layout

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("题型："))
        self.type_checks: dict[QuestionType, QCheckBox] = {}
        for qtype, label in QUESTION_TYPE_LABELS.items():
            check = QCheckBox(label)
            check.setChecked(True)
            check.stateChanged.connect(self._reload_questions)
            self.type_checks[qtype] = check
            filter_row.addWidget(check)
        filter_row.addStretch(1)
        layout.addLayout(filter_row)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["题号", "题型", "题干", "分值"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.AllEditTriggers)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("作业标题："))
        self.title_edit = QLineEdit("函数基础练习")
        bottom.addWidget(self.title_edit, 1)
        self.total_label = QLabel("总分：0")
        bottom.addWidget(self.total_label)
        self.confirm_button = QPushButton("确认作业（保存题目快照）")
        self.confirm_button.setProperty("variant", "primary")
        bottom.addWidget(self.confirm_button)
        layout.addLayout(bottom)

        self.confirm_button.clicked.connect(self._on_confirm)
        self._assignment = None
        self._reload_questions()

    def _reload_questions(self) -> None:
        selected = {t for t, c in self.type_checks.items() if c.isChecked()}
        page = self.services.questions.list_questions(QuestionQuery())
        questions = [q for q in page.items if q.type in selected]
        self.table.setRowCount(len(questions))
        total = 0.0
        self._questions = questions
        for row, question in enumerate(questions):
            max_score = float(question.rubric.get("max_score", 10))
            total += max_score
            values = [
                question.display_no,
                QUESTION_TYPE_LABELS.get(question.type, question.type.value),
                question.stem,
                f"{max_score:g}",
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col < 3:
                    item.setToolTip(value)
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()
        self.total_label.setText(f"总分：{total:g}")

    def on_context_changed(self) -> None:
        self._reload_questions()

    def _on_confirm(self) -> None:
        title = self.title_edit.text().strip() or "未命名作业"
        self._assignment = self.services.questions.create_assignment(
            CreateAssignmentRequest(
                title=title,
                question_ids=[q.question_id for q in self._questions],
            ))
        confirmed = self.services.questions.confirm_assignment(
            self._assignment.assignment_id)
        QMessageBox.information(
            self, "作业已确认",
            f"“{confirmed.title}”已确认，{len(confirmed.question_snapshots)} 道题目的快照已保存。"
            "此后修改题库不会改变这份作业的题干、答案或评分规则。")
