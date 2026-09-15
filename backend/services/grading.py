"""作答导入、客观评分、Python 评测和教师终评服务。"""

from __future__ import annotations

import re
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import exists, func, select

from shared.enums import AssignmentStatus, ErrorCode, QuestionType, ReviewStatus, ScoreSource, TaskKind
from shared.events import EventBus
from shared.events.base import (
    GRADING_COMPLETED,
    GRADING_STARTED,
    SCORE_CONFIRMED,
    SCORE_REVIEW_REQUIRED,
    GradingCompletedPayload,
    GradingStartedPayload,
    ScoreConfirmedPayload,
    ScoreReviewRequiredPayload,
)
from shared.models import ConfirmScoresRequest, ContextSnapshot, ImportPreview, ImportResult, Score, ScoreEvidence, ScoreQuery, TaskHandle

from backend.db.models import (
    Assignment as AssignmentRow,
    AssignmentSnapshot,
    AuditRecord,
    ClassInfo as ClassRow,
    ImportPreviewRecord,
    Score as ScoreRow,
    Student as StudentRow,
    Submission as SubmissionRow,
)
from backend.errors import BackendServiceError, conflict, make_error, not_found, validation
from backend.grading.objective import grade_objective_answer
from backend.grading.python_evaluator import PythonEvaluator
from backend.imports.parsers import parse_import_source
from backend.services.base import ServiceBase, context_from_json
from backend.utils import iso_time, json_dumps, json_loads, now_utc, parse_time


def _score(row: ScoreRow) -> Score:
    return Score(
        score_id=UUID(row.id),
        submission_id=UUID(row.submission_id),
        score=float(row.score),
        max_score=float(row.max_score),
        source=ScoreSource(row.source),
        review_status=ReviewStatus(row.review_status),
        feedback=row.feedback,
        evidence=[ScoreEvidence.model_validate(item) for item in json_loads(row.evidence_json, [])],
    )


class GradingService(ServiceBase):
    def __init__(self, session_factory, project_service, task_service, bus: EventBus, *, read_only: bool = False, llm_service=None) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._projects = project_service
        self._tasks = task_service
        self._bus = bus
        self._llm = llm_service
        self._previews: dict[UUID, ImportPreview] = {}

    def preview_import(self, source: Path, kind: str) -> ImportPreview:
        preview = parse_import_source(source, kind)
        with self.session(write=not self.read_only) as session:
            if self.read_only:
                raise BackendServiceError(make_error(ErrorCode.READ_ONLY_MODE, "当前处于只读恢复模式，不能创建导入预览。"))
            session.add(ImportPreviewRecord(
                id=str(preview.preview_id), kind=preview.kind, source_path=str(source),
                rows_json=json_dumps([row.model_dump(mode="json") for row in preview.rows]),
                issues_json=json_dumps([issue.model_dump(mode="json") for issue in preview.issues]),
                token_hash=str(preview.preview_id),
            ))
        self._previews[preview.preview_id] = preview
        from shared.events.base import IMPORT_PREVIEW_READY, ImportPreviewReadyPayload
        self._bus.publish(IMPORT_PREVIEW_READY, ImportPreviewReadyPayload(preview_id=preview.preview_id, row_count=len(preview.rows), error_count=preview.error_count))
        return preview

    def _load_preview(self, preview_id: UUID) -> tuple[ImportPreview, ImportPreviewRecord]:
        with self.session() as session:
            record = session.get(ImportPreviewRecord, str(preview_id))
            if record is None or record.confirmed:
                raise not_found("导入预览", preview_id)
            preview = self._previews.get(preview_id)
            if preview is None:
                preview = ImportPreview.model_validate({"preview_id": preview_id, "kind": record.kind, "rows": json_loads(record.rows_json, []), "issues": json_loads(record.issues_json, [])})
            return preview, record

    def confirm_import(self, preview_id: UUID) -> ImportResult:
        preview, _ = self._load_preview(preview_id)
        if not preview.can_confirm:
            raise BackendServiceError(make_error(ErrorCode.IMPORT_VALIDATION_FAILED, "导入预览存在错误，修正后才能确认。", {"error_count": preview.error_count}))
        imported = 0
        with self.session(write=True) as session:
            record = session.get(ImportPreviewRecord, str(preview_id))
            if record is None or record.confirmed:
                raise not_found("导入预览", preview_id)
            if preview.kind == "students":
                context = self._projects.get_context()
                class_id = context.class_id
                if class_id is None or context.project_id is None:
                    raise validation("导入学生前必须选择班级。")
                selected_class = session.get(ClassRow, str(class_id))
                if selected_class is None or selected_class.project_id != str(context.project_id):
                    raise not_found("当前项目中的班级", class_id)
                for row in preview.rows:
                    student_id = str(row.values.get("student_id", "")).strip()
                    display_name = str(row.values.get("display_name", "")).strip()
                    if not student_id or not display_name:
                        raise validation("学生名单记录缺少学号或姓名。", {"row": row.row})
                    existing = session.execute(select(StudentRow).where(StudentRow.class_id == str(class_id), StudentRow.student_id == student_id, StudentRow.deleted_at.is_(None))).scalars().first()
                    if existing:
                        raise conflict("导入名单中存在当前班级已有学号。", {"student_id": student_id, "row": row.row})
                    session.add(StudentRow(id=f"{class_id}:{student_id}", class_id=str(class_id), student_id=student_id, display_name=display_name, external_ref=row.values.get("external_ref")))
                    imported += 1
                record.confirmed = True
                return ImportResult(preview_id=preview_id, imported_count=imported, message=f"已导入 {imported} 名学生。")
            context = self._projects.get_context()
            if context.project_id is None or context.class_id is None:
                raise validation("导入作答前必须选择项目和班级。")
            for row in preview.rows:
                values = row.values
                assignment_id = values.get("assignment_id")
                student_id = str(values.get("student_id", "")).strip()
                question_id = values.get("question_id")
                answer = str(values.get("answer", ""))
                if not assignment_id or not question_id:
                    # Python ZIP 预览没有业务列时，绑定当前项目最近确认的作业和
                    # 第一道编程题，仍保留学生多次提交；正式 CSV 必须带完整 ID。
                    assignment = session.execute(select(AssignmentRow).where(AssignmentRow.project_id == str(context.project_id), AssignmentRow.deleted_at.is_(None), AssignmentRow.status == AssignmentStatus.CONFIRMED.value).order_by(AssignmentRow.created_at.desc())).scalars().first()
                    snapshot = None
                    if assignment:
                        snapshot = session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == assignment.id, AssignmentSnapshot.type == QuestionType.PYTHON_CODE.value).order_by(AssignmentSnapshot.display_no)).scalars().first()
                    assignment_id = assignment.id if assignment else assignment_id
                    question_id = snapshot.question_id if snapshot else question_id
                if not assignment_id or not question_id or not student_id:
                    raise validation("作答记录缺少作业、学号或题目 ID。", {"row": row.row})
                assignment = session.get(AssignmentRow, str(assignment_id))
                if assignment is None or assignment.deleted_at is not None or assignment.project_id != str(context.project_id):
                    raise not_found("当前项目中的作业", assignment_id)
                assignment_context = context_from_json(assignment.context_json)
                if assignment_context and assignment_context.class_id and assignment_context.class_id != context.class_id:
                    raise validation("作答所属班级与作业班级不一致。", {"row": row.row})
                if assignment.status in {AssignmentStatus.DRAFT.value, AssignmentStatus.ARCHIVED.value}:
                    raise validation("当前作业状态不能导入作答。", {"state": assignment.status})
                snapshot = session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == assignment.id, AssignmentSnapshot.question_id == str(question_id))).scalars().first()
                if snapshot is None:
                    raise not_found("作业题目快照", question_id)
                student = session.execute(select(StudentRow).where(StudentRow.class_id == str(context.class_id), StudentRow.student_id == student_id, StudentRow.deleted_at.is_(None))).scalars().first()
                if student is None:
                    raise not_found("当前班级中的学生", student_id)
                previous = session.execute(select(SubmissionRow).where(SubmissionRow.assignment_id == str(assignment_id), SubmissionRow.student_id == student_id, SubmissionRow.question_id == str(question_id)).order_by(SubmissionRow.attempt_no.desc())).scalars().first()
                attempt = (previous.attempt_no + 1) if previous else 1
                submitted = parse_time(values.get("submitted_at")) or now_utc()
                session.add(SubmissionRow(id=str(uuid4()), assignment_id=str(assignment_id), student_id=student_id, question_id=str(question_id), answer=answer, submitted_at=submitted, source_file=values.get("source_file"), attempt_no=attempt))
                imported += 1
            record.confirmed = True
        return ImportResult(preview_id=preview_id, imported_count=imported, message=f"已导入 {imported} 条作答记录。")

    def _grading_context(self, assignment_id: UUID) -> ContextSnapshot:
        current = self._projects.get_context()
        with self.session() as session:
            assignment = session.get(AssignmentRow, str(assignment_id))
            if assignment is None or assignment.deleted_at is not None or assignment.project_id != str(current.project_id):
                raise not_found("当前项目中的作业", assignment_id)
            if assignment.status in {AssignmentStatus.DRAFT.value, AssignmentStatus.ARCHIVED.value}:
                raise validation("当前作业状态不能批改。", {"state": assignment.status})
            return context_from_json(assignment.context_json) or current

    def _run_objective_for(self, assignment_id: UUID, task_id: UUID, cancel_event) -> None:
        self._bus.publish(GRADING_STARTED, GradingStartedPayload(task_id=task_id, assignment_id=assignment_id))
        with self.session() as session:
            submissions = session.execute(select(SubmissionRow).where(SubmissionRow.assignment_id == str(assignment_id)).order_by(SubmissionRow.created_at)).scalars().all()
            snapshots = {row.question_id: row for row in session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == str(assignment_id))).scalars().all()}
        objective = [item for item in submissions if snapshots.get(item.question_id) and snapshots[item.question_id].type in {QuestionType.SINGLE_CHOICE.value, QuestionType.MULTIPLE_CHOICE.value, QuestionType.FILL_BLANK.value}]
        self._tasks.update_progress(task_id, 0, len(objective))
        completed = 0
        for submission in objective:
            if cancel_event.is_set():
                break
            snapshot = snapshots[submission.question_id]
            rubric = json_loads(snapshot.rubric_json, {})
            max_score = float(rubric.get("max_score", 10))
            expected = json_loads(snapshot.answer_json, {})
            score, evidence = grade_objective_answer(snapshot.type, expected, submission.answer, max_score, selection_scoring=rubric.get("selection_scoring", "exact"))
            self._save_machine_score(assignment_id, submission.id, score, max_score, ScoreSource.OBJECTIVE_RULE, evidence, "客观题规则评分")
            completed += 1
            self._tasks.update_progress(task_id, completed, len(objective))
        if completed:
            self._set_review_pending(assignment_id)
        self._bus.publish(GRADING_COMPLETED, GradingCompletedPayload(task_id=task_id, assignment_id=assignment_id, completed_count=completed))

    def grade_objective(self, assignment_id: UUID) -> TaskHandle:
        context = self._grading_context(assignment_id)
        holder: dict[str, UUID] = {}

        def runner(cancel_event):
            return self._run_objective_for(assignment_id, holder["task_id"], cancel_event)

        handle = self._tasks.create(TaskKind.GRADING, "客观题评分", "builtin.grading", context)
        holder["task_id"] = handle.task_id
        self._tasks.register_runner(handle.task_id, runner)
        self._tasks.start(handle.task_id)
        return handle

    def grade_python(self, assignment_id: UUID) -> TaskHandle:
        context = self._grading_context(assignment_id)
        holder: dict[str, UUID] = {}

        def runner(cancel_event):
            return self._run_python_for(assignment_id, holder["task_id"], cancel_event)

        handle = self._tasks.create(TaskKind.CODE_EVALUATION, "Python 代码评测", "builtin.grading", context)
        holder["task_id"] = handle.task_id
        self._tasks.register_runner(handle.task_id, runner)
        self._tasks.start(handle.task_id)
        return handle

    def _run_python_for(self, assignment_id: UUID, task_id: UUID, cancel_event) -> None:
        self._bus.publish(GRADING_STARTED, GradingStartedPayload(task_id=task_id, assignment_id=assignment_id))
        with self.session() as session:
            submissions = session.execute(select(SubmissionRow).where(SubmissionRow.assignment_id == str(assignment_id)).order_by(SubmissionRow.created_at)).scalars().all()
            snapshots = {row.question_id: row for row in session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == str(assignment_id))).scalars().all()}
        code_submissions = [item for item in submissions if snapshots.get(item.question_id) and snapshots[item.question_id].type == QuestionType.PYTHON_CODE.value]
        self._tasks.update_progress(task_id, 0, len(code_submissions))
        evaluator = PythonEvaluator()
        completed = 0
        for submission in code_submissions:
            if cancel_event.is_set():
                break
            snapshot = snapshots[submission.question_id]
            answer = json_loads(snapshot.answer_json, {})
            tests = answer.get("tests", []) if isinstance(answer, dict) else []
            function_name = self._infer_function_name(snapshot.stem)
            rubric = json_loads(snapshot.rubric_json, {})
            result = evaluator.evaluate(submission.answer, tests, function_name=function_name, expected_parameters=rubric.get("expected_parameters"))
            max_score = float(rubric.get("max_score", 10))
            scaled_score = round(max_score * result.score / max(result.max_score, 1), 3)
            evidence = [{"kind": "test_case", "label": str(case.get("index", i + 1)), "value": "passed" if case.get("passed") else "failed"} for i, case in enumerate(result.test_cases)]
            evidence.append({"kind": "ast", "label": "violations", "value": "; ".join(result.violations) or "none"})
            evidence.extend([
                {"kind": "score_component", "label": "correctness_70", "value": str(round(7 * result.passed_count / len(tests), 3) if tests else 0)},
                {"kind": "score_component", "label": "structure_20", "value": str(round(result.structure_score * 0.4, 3))},
                {"kind": "score_component", "label": "readability_10", "value": str(result.readability_score)},
                {"kind": "runtime", "label": "status", "value": "timeout" if result.timed_out else (result.runtime_error or "ok")},
            ])
            self._save_machine_score(assignment_id, submission.id, scaled_score, max_score, ScoreSource.PYTHON_EVALUATOR, evidence, "Python 受限评测")
            completed += 1
            self._tasks.update_progress(task_id, completed, len(code_submissions))
        if completed:
            self._set_review_pending(assignment_id)
        self._bus.publish(GRADING_COMPLETED, GradingCompletedPayload(task_id=task_id, assignment_id=assignment_id, completed_count=completed))

    @staticmethod
    def _infer_function_name(stem: str) -> str | None:
        match = re.search(r"函数\s+([A-Za-z_]\w*)", stem)
        return match.group(1) if match else None

    def draft_short_answer_review(self, assignment_id: UUID) -> TaskHandle:
        context = self._grading_context(assignment_id)
        holder: dict[str, UUID] = {}

        def runner(cancel_event):
            return self._run_short_answer_for(assignment_id, holder["task_id"], cancel_event)

        handle = self._tasks.create(TaskKind.GRADING, "简答题 AI 初评", "builtin.grading", context)
        holder["task_id"] = handle.task_id
        self._tasks.register_runner(handle.task_id, runner)
        self._tasks.start(handle.task_id)
        return handle

    def _run_short_answer_for(self, assignment_id: UUID, task_id: UUID, cancel_event) -> None:
        if self._llm is None or not self._llm.get_status().ai_enabled:
            raise BackendServiceError(make_error(ErrorCode.AI_NOT_CONFIGURED, "尚未配置模型，无法进行简答题 AI 初评。"))
        # 真实模型桥接由 LLMService 提供；评分草稿仍单独写入 machine score。
        with self.session() as session:
            submissions = session.execute(select(SubmissionRow).where(SubmissionRow.assignment_id == str(assignment_id)).order_by(SubmissionRow.created_at)).scalars().all()
            snapshots = {row.question_id: row for row in session.execute(select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == str(assignment_id))).scalars().all()}
        candidates = [s for s in submissions if snapshots.get(s.question_id) and snapshots[s.question_id].type == QuestionType.SHORT_ANSWER.value]
        self._tasks.update_progress(task_id, 0, len(candidates))
        for index, submission in enumerate(candidates, start=1):
            if cancel_event.is_set():
                break
            snapshot = snapshots[submission.question_id]
            reference = json_loads(snapshot.answer_json, {}).get("reference", "")
            draft = self._llm.review_short_answer(submission.answer, reference, snapshot.stem)
            score = float(draft.get("score", 0))
            max_score = float(json_loads(snapshot.rubric_json, {}).get("max_score", 10))
            evidence = draft.get("evidence", [{"kind": "llm", "label": "confidence", "value": str(draft.get("confidence", ""))}])
            self._save_machine_score(assignment_id, submission.id, min(max_score, max(0, score)), max_score, ScoreSource.LLM_DRAFT, evidence, str(draft.get("feedback", "模型初评，待教师复核")), confidence=draft.get("confidence"))
            self._tasks.update_progress(task_id, index, len(candidates))
        if candidates:
            self._set_review_pending(assignment_id)

    def _save_machine_score(self, assignment_id: UUID, submission_id: str, score: float, max_score: float, source: ScoreSource, evidence: list[dict], feedback: str, confidence: float | None = None) -> None:
        with self.session(write=True) as session:
            final = session.execute(select(ScoreRow).where(ScoreRow.assignment_id == str(assignment_id), ScoreRow.submission_id == submission_id, ScoreRow.source == ScoreSource.TEACHER_FINAL.value)).scalars().first()
            if final is not None:
                return
            existing = session.execute(select(ScoreRow).where(ScoreRow.assignment_id == str(assignment_id), ScoreRow.submission_id == submission_id, ScoreRow.source == source.value).order_by(ScoreRow.created_at.desc())).scalars().first()
            if existing:
                existing.score, existing.feedback, existing.evidence_json = score, feedback, json_dumps(evidence)
                existing.confidence = confidence
                existing.max_score = max_score
                existing.review_status = ReviewStatus.PENDING.value
                score_id = UUID(existing.id)
            else:
                row = ScoreRow(id=str(uuid4()), assignment_id=str(assignment_id), submission_id=submission_id, score=score, max_score=max_score, source=source.value, review_status=ReviewStatus.PENDING.value, feedback=feedback, evidence_json=json_dumps(evidence), confidence=confidence)
                session.add(row)
                session.flush()
                score_id = UUID(row.id)
            assignment = session.get(AssignmentRow, str(assignment_id))
            session.add(AuditRecord(id=str(uuid4()), project_id=assignment.project_id if assignment else None, action="machine_grade", resource_type="score", resource_id=str(score_id), summary=f"source={source.value}"))
        self._bus.publish(SCORE_REVIEW_REQUIRED, ScoreReviewRequiredPayload(score_id=score_id, assignment_id=assignment_id))

    def _set_review_pending(self, assignment_id: UUID) -> None:
        with self.session(write=True) as session:
            row = session.get(AssignmentRow, str(assignment_id))
            if row and row.status in {AssignmentStatus.CONFIRMED.value, AssignmentStatus.ASSIGNED.value, AssignmentStatus.GRADING.value}:
                row.status = AssignmentStatus.REVIEW_PENDING.value

    def list_scores(self, query: ScoreQuery) -> list[Score]:
        with self.session() as session:
            stmt = select(ScoreRow).where(ScoreRow.assignment_id == str(query.assignment_id)).order_by(ScoreRow.created_at)
            if query.review_status:
                stmt = stmt.where(ScoreRow.review_status == query.review_status.value)
            return [_score(row) for row in session.execute(stmt).scalars().all()]

    def confirm_teacher_scores(self, request: ConfirmScoresRequest) -> int:
        count = 0
        confirmed_ids: list[UUID] = []
        with self.session(write=True) as session:
            assignment = session.get(AssignmentRow, str(request.assignment_id))
            if assignment is None or assignment.deleted_at is not None:
                raise not_found("作业", request.assignment_id)
            for score_input in request.scores:
                score_id = score_input.score_id
                score_value = score_input.score
                feedback = score_input.feedback
                machine = session.get(ScoreRow, str(score_id))
                if machine is None or machine.assignment_id != str(request.assignment_id):
                    raise not_found("待确认评分", score_id)
                if machine.source == ScoreSource.TEACHER_FINAL.value:
                    raise validation("教师终评只能从机器初评确认。")
                if score_value < 0 or score_value > float(machine.max_score):
                    raise validation("教师终评分数必须在 0 到满分之间。")
                existing = session.execute(select(ScoreRow).where(ScoreRow.parent_score_id == machine.id, ScoreRow.source == ScoreSource.TEACHER_FINAL.value)).scalars().first()
                if existing:
                    if float(existing.score) != float(score_value) or existing.feedback != feedback:
                        raise conflict("教师终评已经确认，不能静默覆盖。", {"score_id": existing.id})
                else:
                    final = ScoreRow(id=str(uuid4()), assignment_id=machine.assignment_id, submission_id=machine.submission_id, score=score_value, max_score=machine.max_score, source=ScoreSource.TEACHER_FINAL.value, review_status=ReviewStatus.CONFIRMED.value, feedback=feedback, evidence_json=machine.evidence_json, parent_score_id=machine.id, confirmed_at=now_utc())
                    session.add(final)
                    session.flush()
                    final_id = UUID(final.id)
                    session.add(AuditRecord(id=str(uuid4()), project_id=assignment.project_id, action="confirm_teacher_score", resource_type="score", resource_id=str(final_id), summary="教师确认终评"))
                    confirmed_ids.append(final_id)
                machine.review_status = ReviewStatus.REVIEWED.value
                count += 1
            if count:
                unconfirmed_submissions = session.scalar(
                    select(func.count())
                    .select_from(SubmissionRow)
                    .where(
                        SubmissionRow.assignment_id == assignment.id,
                        ~exists(
                            select(ScoreRow.id).where(
                                ScoreRow.submission_id == SubmissionRow.id,
                                ScoreRow.source == ScoreSource.TEACHER_FINAL.value,
                            )
                        ),
                    )
                )
                assignment.status = AssignmentStatus.COMPLETED.value if unconfirmed_submissions == 0 else AssignmentStatus.REVIEW_PENDING.value
        for final_id in confirmed_ids:
            self._bus.publish(SCORE_CONFIRMED, ScoreConfirmedPayload(score_id=final_id, assignment_id=request.assignment_id))
        return count

    def list_submissions(self, assignment_id: UUID) -> list[dict]:
        with self.session() as session:
            rows = session.execute(select(SubmissionRow).where(SubmissionRow.assignment_id == str(assignment_id)).order_by(SubmissionRow.created_at)).scalars().all()
            return [{"submission_id": row.id, "student_id": row.student_id, "question_id": row.question_id, "answer": row.answer, "attempt_no": row.attempt_no, "submitted_at": iso_time(row.submitted_at)} for row in rows]
