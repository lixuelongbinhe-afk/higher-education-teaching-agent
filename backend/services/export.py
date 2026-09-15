"""Excel 导出服务及隐私最小化数据聚合。"""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select

from shared.enums import ScoreSource
from shared.models import ExcelExportRequest

from backend.db.models import Assignment, Question, Score, Submission
from backend.exports.excel import ExcelExporter, TrustedFormula
from backend.services.base import ServiceBase


class ExportService(ServiceBase):
    def __init__(self, session_factory, project_service, analytics_service, task_service, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._projects = project_service
        self._analytics = analytics_service
        self._exporter = ExcelExporter(task_service, self._collect, read_only=read_only)

    def export_excel(self, request: ExcelExportRequest):
        return self._exporter.submit(request, self._projects.get_context())

    def _collect(self, request: ExcelExportRequest) -> dict[str, list[list]]:
        context = self._projects.get_context()
        project_id = context.project_id
        result: dict[str, list[list]] = {
            "成绩": [["作业", "学生编号", "题目编号", "得分", "满分", "来源"]],
            "班级统计": [["作业", "平均分", "人数", "校验公式"]],
            "知识点": [["知识点", "得分率", "样本数"]],
            "建议": [["对象", "建议", "依据"]],
            "趋势图": [["作业", "平均分", "满分", "人数"]],
        }
        if project_id is None:
            return result
        with self.session() as session:
            assignments_stmt = select(Assignment).where(Assignment.project_id == str(project_id), Assignment.deleted_at.is_(None))
            if request.assignment_id:
                assignments_stmt = assignments_stmt.where(Assignment.id == str(request.assignment_id))
            assignments = session.execute(assignments_stmt.order_by(Assignment.created_at)).scalars().all()
            for assignment in assignments:
                rows = session.execute(select(Score, Submission).join(Submission, Submission.id == Score.submission_id).where(Score.assignment_id == assignment.id, Score.source == ScoreSource.TEACHER_FINAL.value)).all()
                totals: dict[str, float] = defaultdict(float)
                maxima: dict[str, float] = defaultdict(float)
                for score, submission in rows:
                    result["成绩"].append([assignment.title, submission.student_id, submission.question_id, float(score.score), float(score.max_score), "teacher_final"])
                    totals[submission.student_id] += float(score.score)
                    maxima[submission.student_id] += float(score.max_score)
                if totals:
                    average = sum(totals.values()) / len(totals)
                    max_score = max(maxima.values()) if maxima else 0
                    result["班级统计"].append([assignment.title, round(average, 3), len(totals), TrustedFormula("=B%d" % (len(result["班级统计"]) + 1), round(average, 3))])
                    result["趋势图"].append([assignment.title, round(average, 3), max_score, len(totals)])
        recommendations = self._analytics.get_recommendations(__import__("shared.models", fromlist=["RecommendationQuery"]).RecommendationQuery(class_id=request.class_id))
        for item in recommendations:
            evidence = "; ".join(f"{entry.knowledge_id}:{entry.mastery:.2f},n={entry.sample_size}" for entry in item.evidence)
            result["建议"].append([item.target_id, item.text, evidence])
        return result
