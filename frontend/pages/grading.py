"""作业批改：导入预览、机器初评分区、教师终评确认。"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from shared.enums import ReviewStatus, ScoreSource
from shared.models import ConfirmScoresRequest, ScoreQuery, TeacherScoreInput
from frontend.pages.base import BasePage
from frontend.widgets.import_preview import ImportPreviewWidget

SOURCE_LABELS = {
    ScoreSource.OBJECTIVE_RULE: "客观题规则",
    ScoreSource.PYTHON_EVALUATOR: "Python 评测",
    ScoreSource.LLM_DRAFT: "AI 初评（待复核）",
    ScoreSource.TEACHER_FINAL: "教师终评",
}
REVIEW_LABELS = {
    ReviewStatus.PENDING: "待复核",
    ReviewStatus.REVIEWED: "已复核",
    ReviewStatus.CONFIRMED: "已确认",
    ReviewStatus.REJECTED: "已拒绝",
}


class GradingPage(BasePage):
    page_id = "builtin.grading"
    page_title = "作业批改"

    def build_ui(self) -> None:
        layout = self._root_layout

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("作业："))
        self.assignment_combo = QComboBox()
        top_row.addWidget(self.assignment_combo, 1)
        self.import_button = QPushButton("选择作答文件…")
        top_row.addWidget(self.import_button)
        layout.addLayout(top_row)

        self.preview_widget = ImportPreviewWidget(self)
        self.preview_widget.hide()
        layout.addWidget(self.preview_widget, 1)

        actions_row = QHBoxLayout()
        self.objective_button = QPushButton("客观题评分")
        self.python_button = QPushButton("Python 代码评测")
        self.llm_button = QPushButton("简答题 AI 初评")
        for b in (self.objective_button, self.python_button, self.llm_button):
            actions_row.addWidget(b)
        actions_row.addStretch(1)
        layout.addLayout(actions_row)

        review_group = QGroupBox("教师复核与终评（确认后才计入正式成绩）")
        review_layout = QVBoxLayout(review_group)
        self.score_table = QTableWidget(0, 6)
        self.score_table.setHorizontalHeaderLabels(
            ["学生", "题目", "来源", "分数", "状态", "反馈"])
        self.score_table.horizontalHeader().setStretchLastSection(True)
        review_layout.addWidget(self.score_table)
        confirm_row = QHBoxLayout()
        self.confirm_scores_button = QPushButton("确认终评")
        self.confirm_scores_button.setProperty("variant", "primary")
        confirm_row.addStretch(1)
        confirm_row.addWidget(self.confirm_scores_button)
        review_layout.addLayout(confirm_row)
        layout.addWidget(review_group, 1)

        self._preview = None
        self._python_eval_confirmed = False

        self.import_button.clicked.connect(self._on_import)
        self.preview_widget.confirm_requested.connect(self._on_confirm_import)
        self.preview_widget.cancel_requested.connect(self.preview_widget.hide)
        self.objective_button.clicked.connect(self._on_grade_objective)
        self.python_button.clicked.connect(self._on_grade_python)
        self.llm_button.clicked.connect(self._on_grade_llm)
        self.confirm_scores_button.clicked.connect(self._on_confirm_scores)
        self._reload_assignments()
        self._update_ai_state()

    # ---- 数据加载 ----

    def _reload_assignments(self) -> None:
        self.assignment_combo.clear()
        self._assignments = self.services.questions.list_assignments()
        for a in self._assignments:
            self.assignment_combo.addItem(f"{a.title}（{a.status.value}）", a.assignment_id)

    def _current_assignment_id(self):
        return self.assignment_combo.currentData()

    def on_context_changed(self) -> None:
        self._reload_assignments()
        self._update_ai_state()

    def _update_ai_state(self) -> None:
        reason = self.ai_disabled_reason()
        self.set_ai_action_enabled(self.llm_button, reason is None, reason)

    # ---- 导入 ----

    def _on_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择学生作答文件", "", "作答文件 (*.xlsx *.csv *.zip);;所有文件 (*)")
        if not path:
            return
        from pathlib import Path
        self._preview = self.services.grading.preview_import(Path(path), "submissions")
        self.preview_widget.set_preview(self._preview)
        self.preview_widget.show()

    def _on_confirm_import(self) -> None:
        if self._preview is None:
            return
        result = self.services.grading.confirm_import(self._preview.preview_id)
        QMessageBox.information(self, "导入完成", f"已导入 {result.imported_count} 行作答记录。")
        self.preview_widget.hide()

    # ---- 批改 ----

    def _on_grade_objective(self) -> None:
        assignment_id = self._current_assignment_id()
        if assignment_id is None:
            QMessageBox.information(self, "无法批改", "请先在“组卷出题”确认一份作业。")
            return
        self.services.grading.grade_objective(assignment_id)
        self._reload_scores()

    def _on_grade_python(self) -> None:
        assignment_id = self._current_assignment_id()
        if assignment_id is None:
            QMessageBox.information(self, "无法评测", "请先在“组卷出题”确认一份作业。")
            return
        if not self._python_eval_confirmed:
            answer = QMessageBox.question(
                self, "代码评测说明",
                "Python 评测在受限子进程中运行教师确认的课堂作业代码，"
                "包含 AST 检查、测试用例和超时限制；这是可信教学作业评测，"
                "不是系统级安全沙箱。是否继续？")
            if answer != QMessageBox.StandardButton.Yes:
                return
            self._python_eval_confirmed = True
        self.services.grading.grade_python(assignment_id)
        self._reload_scores()

    def _on_grade_llm(self) -> None:
        reason = self.ai_disabled_reason()
        if reason:
            QMessageBox.information(self, "AI 不可用", reason)
            return
        assignment_id = self._current_assignment_id()
        if assignment_id is None:
            QMessageBox.information(self, "无法初评", "请先在“组卷出题”确认一份作业。")
            return
        self.services.grading.draft_short_answer_review(assignment_id)
        QMessageBox.information(
            self, "初评任务已创建",
            "简答题 AI 初评已进入任务中心；初评结果为草稿，需教师复核确认后才计入成绩。")
        self._reload_scores()

    # ---- 复核与终评 ----

    def _reload_scores(self) -> None:
        assignment_id = self._current_assignment_id()
        if assignment_id is None:
            self.score_table.setRowCount(0)
            return
        scores = self.services.grading.list_scores(ScoreQuery(assignment_id=assignment_id))
        self.score_table.setRowCount(len(scores))
        for row, score in enumerate(scores):
            values = [
                score.submission_id.hex[:8],
                str(score.score_id)[:8],
                SOURCE_LABELS.get(score.source, score.source.value),
                f"{score.score:g}/{score.max_score:g}",
                REVIEW_LABELS.get(score.review_status, score.review_status.value),
                score.feedback,
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(256, str(score.score_id))
                self.score_table.setItem(row, col, item)

    def _on_confirm_scores(self) -> None:
        assignment_id = self._current_assignment_id()
        if assignment_id is None:
            return
        inputs: list[TeacherScoreInput] = []
        for row in range(self.score_table.rowCount()):
            id_item = self.score_table.item(row, 0)
            score_item = self.score_table.item(row, 3)
            feedback_item = self.score_table.item(row, 5)
            if id_item is None or score_item is None:
                continue
            raw = score_item.text().split("/")[0]
            try:
                value = float(raw)
            except ValueError:
                continue
            from uuid import UUID
            inputs.append(TeacherScoreInput(
                score_id=UUID(id_item.data(256)),
                score=value,
                feedback=feedback_item.text() if feedback_item else "",
            ))
        if not inputs:
            QMessageBox.information(self, "没有可确认的成绩", "当前没有待确认的评分记录。")
            return
        count = self.services.grading.confirm_teacher_scores(
            ConfirmScoresRequest(assignment_id=assignment_id, scores=inputs))
        QMessageBox.information(self, "终评已确认", f"已确认 {count} 条教师终评，正式成绩已入库。")
