"""显式演示项目数据装载。"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select

from shared.enums import AssignmentStatus, ReviewStatus, ScoreSource

from backend.db.models import Assignment, AssignmentSnapshot, ClassInfo, Project, Question, Score, Student, Submission
from backend.services.base import ServiceBase, context_json
from backend.utils import json_dumps, json_loads, now_utc
from shared.models import ContextSnapshot


class DemoDataService(ServiceBase):
    """只对 ``is_demo`` 项目写入固定合成数据。"""

    def __init__(self, session_factory, question_service, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._questions = question_service

    def seed_project(self, project_id: UUID) -> None:
        self._questions.seed_demo(project_id)
        with self.session(write=True) as session:
            if session.execute(select(Assignment).where(Assignment.project_id == str(project_id))).scalars().first():
                return
            cls = session.execute(select(ClassInfo).where(ClassInfo.project_id == str(project_id), ClassInfo.deleted_at.is_(None))).scalars().first()
            project = session.get(Project, str(project_id))
            if project is None:
                return
            students = session.execute(select(Student).where(Student.class_id == cls.id, Student.deleted_at.is_(None)).order_by(Student.student_id)).scalars().all() if cls else []
            questions = session.execute(select(Question).where(Question.project_id == str(project_id), Question.deleted_at.is_(None)).order_by(Question.display_no)).scalars().all()
            stamp = now_utc()
            for assignment_index in range(3):
                assignment_id = str(uuid4())
                context = ContextSnapshot(workspace_id=UUID(project.workspace_id), project_id=project_id, course_id="python-functions-101", course_version="1.0.0", class_id=UUID(cls.id) if cls else None)
                assignment = Assignment(
                    id=assignment_id,
                    project_id=str(project_id),
                    title=f"函数基础练习 {assignment_index + 1}",
                    status=AssignmentStatus.COMPLETED.value,
                    submission_policy="highest",
                    selected_question_ids_json=json_dumps([question.id for question in questions]),
                    context_json=context_json(context),
                    confirmed_at=stamp - timedelta(days=(2 - assignment_index) * 7),
                )
                session.add(assignment)
                session.flush()
                for question in questions:
                    session.add(AssignmentSnapshot(
                        id=str(uuid4()), assignment_id=assignment_id, question_id=question.id,
                        course_version="1.0.0", type=question.type, display_no=question.display_no,
                        stem=question.stem, options_json=question.options_json,
                        answer_json=question.answer_json, rubric_json=question.rubric_json,
                        metadata_json=question.metadata_json,
                    ))
                session.flush()
                for student_index, student in enumerate(students):
                    for question_index, question in enumerate(questions):
                        submission_id = str(uuid4())
                        max_score = float(json_loads(question.rubric_json, {}).get("max_score", 10))
                        score_value = min(max_score, 5.0 + assignment_index + (2 - student_index) * 0.5 + (question_index % 2) * 0.5)
                        session.add(Submission(
                            id=submission_id, assignment_id=assignment_id, student_id=student.student_id,
                            question_id=question.id, answer="[演示作答]", submitted_at=assignment.confirmed_at,
                            source_file=None, attempt_no=1,
                        ))
                        session.flush()
                        machine_id = str(uuid4())
                        machine_source = ScoreSource.PYTHON_EVALUATOR if question.type == "python_code" else ScoreSource.OBJECTIVE_RULE
                        if question.type == "short_answer":
                            machine_source = ScoreSource.LLM_DRAFT
                        session.add(Score(
                            id=machine_id, assignment_id=assignment_id, submission_id=submission_id,
                            score=score_value, max_score=max_score, source=machine_source.value,
                            review_status=ReviewStatus.REVIEWED.value, feedback="演示机器初评",
                            evidence_json=json_dumps([{"kind": "demo", "label": "synthetic", "value": "true"}]),
                        ))
                        session.add(Score(
                            id=str(uuid4()), assignment_id=assignment_id, submission_id=submission_id,
                            score=score_value, max_score=max_score, source=ScoreSource.TEACHER_FINAL.value,
                            review_status=ReviewStatus.CONFIRMED.value, feedback="演示教师终评",
                            evidence_json=json_dumps([{"kind": "demo", "label": "synthetic", "value": "true"}]),
                            parent_score_id=machine_id, confirmed_at=assignment.confirmed_at,
                        ))

    def reset_projects(self, project_ids: set[UUID]) -> None:
        # 项目服务已执行软删除。业务子记录保留用于显式恢复和审计，所有
        # 普通查询都经 project_id 隔离，不会进入真实项目。
        return None
