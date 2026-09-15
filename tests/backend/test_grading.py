from __future__ import annotations

import csv
from pathlib import Path

import pytest
from sqlalchemy import select

from backend.catalog import demo_questions
from backend.db.models import AuditRecord
from backend.errors import BackendServiceError
from backend.grading.objective import grade_objective_answer, normalize_answer
from backend.grading.python_evaluator import PythonEvaluator
from shared.enums import ErrorCode, QuestionType, ScoreSource, SelectionScoring, TaskState
from shared.events.base import SCORE_CONFIRMED
from shared.models import ConfirmScoresRequest, CreateAssignmentRequest, ScoreQuery, SetContextRequest, TeacherScoreInput, TrendQuery


def _prepare_assignment(services, *, question_index: int = 0, max_score: float = 10):
    context = services.projects.get_context()
    assert context.project_id is not None
    cls = services.projects.create_class("Python 1 班", context.project_id)
    services.projects.add_student(cls.id, "S001", "学生 1")
    services.projects.set_context(
        SetContextRequest(
            project_id=context.project_id,
            course_id="python-functions-101",
            class_id=cls.id,
        )
    )
    question = demo_questions(context.project_id)[question_index]
    question = question.model_copy(
        update={"rubric": {**question.rubric, "max_score": max_score}}
    )
    question = services.questions.save_question(question)
    assignment = services.questions.create_assignment(
        CreateAssignmentRequest(title="评分回归", question_ids=[question.question_id])
    )
    assignment = services.questions.confirm_assignment(assignment.assignment_id)
    return assignment, question


def _import_submission(services, path: Path, assignment, question, *, rows: list[dict] | None = None):
    values = rows or [
        {
            "assignment_id": assignment.assignment_id,
            "student_id": "S001",
            "question_id": question.question_id,
            "answer": question.answer.get("keys", [""])[0],
        }
    ]
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["assignment_id", "student_id", "question_id", "answer"],
        )
        writer.writeheader()
        writer.writerows(values)
    preview = services.grading.preview_import(path, "submissions")
    assert preview.can_confirm
    return services.grading.confirm_import(preview.preview_id)


def test_objective_rules_cover_exact_partial_and_fill_normalization():
    assert grade_objective_answer(QuestionType.SINGLE_CHOICE, {"keys": ["B"]}, "B", 10)[0] == 10
    assert grade_objective_answer(QuestionType.MULTIPLE_CHOICE, {"keys": ["A", "C"]}, "A", 10, selection_scoring=SelectionScoring.PARTIAL)[0] == 5
    assert grade_objective_answer(QuestionType.MULTIPLE_CHOICE, {"keys": ["A", "C"]}, "A,D", 10, selection_scoring=SelectionScoring.PARTIAL)[0] == 0
    assert grade_objective_answer(QuestionType.FILL_BLANK, {"accepted": ["参数列表"]}, " 参 数 列 表 ", 10)[0] == 10
    assert normalize_answer("Ａ B") == "ab"


def test_python_evaluator_success_ast_rejection_and_timeout():
    evaluator = PythonEvaluator(timeout_seconds=0.2)
    success = evaluator.evaluate("def add(a, b):\n    return a + b\n", [{"args": [1, 2], "expect": 3}], function_name="add", expected_parameters=["a", "b"])
    assert success.passed_count == 1
    assert success.score >= 9
    rejected = evaluator.evaluate("import os\ndef add(a,b): return a+b", [], function_name="add")
    assert rejected.score == 0 and rejected.violations
    timeout = evaluator.evaluate("def add(a,b):\n    while True: pass", [{"args": [1, 2], "expect": 3}], function_name="add")
    assert timeout.timed_out and timeout.score == 0
    excessive_output = PythonEvaluator().evaluate(
        "def noisy():\n    print('x' * 40000)\n    return 1\n",
        [{"args": [], "expect": 1}],
        function_name="noisy",
    )
    assert excessive_output.score < excessive_output.max_score
    assert "输出超过限制" in (excessive_output.runtime_error or "")


def test_machine_score_requires_teacher_final_before_trend(services, tmp_path: Path):
    assignment, question = _prepare_assignment(services)
    _import_submission(services, tmp_path / "submissions.csv", assignment, question)
    task = services.grading.grade_objective(assignment.assignment_id)
    assert services.tasks.get(task.task_id).state is TaskState.SUCCEEDED
    machine = services.grading.list_scores(ScoreQuery(assignment_id=assignment.assignment_id))
    assert len(machine) == 1 and machine[0].source is ScoreSource.OBJECTIVE_RULE
    assert services.analytics.get_trend(TrendQuery()).points == []
    count = services.grading.confirm_teacher_scores(ConfirmScoresRequest(assignment_id=assignment.assignment_id, scores=[TeacherScoreInput(score_id=machine[0].score_id, score=machine[0].score, feedback="教师确认")]))
    assert count == 1
    scores = services.grading.list_scores(ScoreQuery(assignment_id=assignment.assignment_id))
    assert [item.source for item in scores] == [ScoreSource.OBJECTIVE_RULE, ScoreSource.TEACHER_FINAL]
    assert len(services.analytics.get_trend(TrendQuery()).points) == 1


def test_teacher_score_confirmation_is_idempotent_and_conflicts_on_change(services, tmp_path: Path):
    assignment, question = _prepare_assignment(services)
    _import_submission(services, tmp_path / "idempotent.csv", assignment, question)
    services.grading.grade_objective(assignment.assignment_id)
    machine = services.grading.list_scores(ScoreQuery(assignment_id=assignment.assignment_id))[0]
    request = ConfirmScoresRequest(
        assignment_id=assignment.assignment_id,
        scores=[TeacherScoreInput(score_id=machine.score_id, score=machine.score, feedback="教师确认")],
    )
    events = []
    services.bus.subscribe(SCORE_CONFIRMED, lambda _name, payload: events.append(payload.score_id))

    assert services.grading.confirm_teacher_scores(request) == 1
    assert services.grading.confirm_teacher_scores(request) == 1
    scores = services.grading.list_scores(ScoreQuery(assignment_id=assignment.assignment_id))
    assert sum(item.source is ScoreSource.TEACHER_FINAL for item in scores) == 1
    with services.database.session() as session:
        audits = session.execute(
            select(AuditRecord).where(AuditRecord.action == "confirm_teacher_score")
        ).scalars().all()
    assert len(audits) == 1
    assert len(events) == 1

    changed = request.model_copy(
        update={
            "scores": [
                TeacherScoreInput(
                    score_id=machine.score_id,
                    score=max(0, machine.score - 1),
                    feedback="修改后分数",
                )
            ]
        }
    )
    with pytest.raises(BackendServiceError) as caught:
        services.grading.confirm_teacher_scores(changed)
    assert caught.value.error.code is ErrorCode.CONFLICT


def test_submission_import_rolls_back_all_rows_for_unknown_student(services, tmp_path: Path):
    assignment, question = _prepare_assignment(services)
    rows = [
        {
            "assignment_id": assignment.assignment_id,
            "student_id": "S001",
            "question_id": question.question_id,
            "answer": "B",
        },
        {
            "assignment_id": assignment.assignment_id,
            "student_id": "UNKNOWN",
            "question_id": question.question_id,
            "answer": "B",
        },
    ]
    with pytest.raises(BackendServiceError) as caught:
        _import_submission(services, tmp_path / "rollback.csv", assignment, question, rows=rows)
    assert caught.value.error.code is ErrorCode.NOT_FOUND
    assert services.grading.list_submissions(assignment.assignment_id) == []


def test_python_score_scales_to_question_max_score(services, tmp_path: Path):
    assignment, question = _prepare_assignment(services, question_index=6, max_score=25)
    rows = [
        {
            "assignment_id": assignment.assignment_id,
            "student_id": "S001",
            "question_id": question.question_id,
            "answer": "def add(a, b):\n    return a + b\n",
        }
    ]
    _import_submission(services, tmp_path / "python.csv", assignment, question, rows=rows)

    task = services.grading.grade_python(assignment.assignment_id)
    assert services.tasks.get(task.task_id).state is TaskState.SUCCEEDED
    score = services.grading.list_scores(ScoreQuery(assignment_id=assignment.assignment_id))[0]
    assert score.source is ScoreSource.PYTHON_EVALUATOR
    assert score.max_score == 25
    assert score.score == pytest.approx(23.75)
    assert {item.label for item in score.evidence} >= {
        "correctness_70",
        "structure_20",
        "readability_10",
    }
