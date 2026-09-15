from __future__ import annotations

from sqlalchemy import select

from backend.db.models import Question as QuestionRow
from backend.errors import BackendServiceError
from shared.enums import AssignmentStatus, ErrorCode
from shared.models import CreateAssignmentRequest, CreateProjectRequest, QuestionQuery, SetContextRequest


def test_container_matches_frontend_service_shape(services):
    assert all(hasattr(services, name) for name in ("bus", "tasks", "projects", "courses", "contents", "questions", "grading", "analytics", "llm", "plugins", "exports"))


def test_default_workspace_courses_questions_and_project_isolation(services):
    first = services.projects.get_context().project_id
    assert first is not None
    assert len(services.courses.list_courses()) == 3
    assert services.questions.list_questions(QuestionQuery()).total == 0
    other = services.projects.create_project(CreateProjectRequest(name="另一个项目", course_id="python-functions-101"))
    services.projects.set_context(SetContextRequest(project_id=other.id, course_id="python-functions-101"))
    assert services.questions.list_questions(QuestionQuery()).total == 0
    services.projects.set_context(SetContextRequest(project_id=first))
    assert services.questions.list_questions(QuestionQuery()).total == 0


def test_assignment_confirmation_uses_selected_immutable_snapshots(services):
    demo = services.projects.load_demo_project()
    cls = services.projects.list_classes(demo.id)[0]
    services.projects.set_context(SetContextRequest(project_id=demo.id, course_id="python-functions-101", class_id=cls.id))
    questions = services.questions.list_questions(QuestionQuery()).items
    selected = list(reversed(questions[:2]))
    assignment = services.questions.create_assignment(CreateAssignmentRequest(title="快照测试", question_ids=[item.question_id for item in selected]))
    confirmed = services.questions.confirm_assignment(assignment.assignment_id)
    assert confirmed.status is AssignmentStatus.CONFIRMED
    assert [item.question_id for item in confirmed.question_snapshots] == [item.question_id for item in selected]
    old_stem = confirmed.question_snapshots[0].stem
    changed = selected[0].model_copy(update={"stem": "题库已修改"})
    services.questions.save_question(changed)
    reloaded = services.questions.get_assignment(assignment.assignment_id)
    assert reloaded is not None
    assert reloaded.question_snapshots[0].stem == old_stem


def test_invalid_assignment_transition_and_unknown_question_rollback(services):
    from uuid import uuid4

    assignment = services.questions.create_assignment(CreateAssignmentRequest(title="非法题目", question_ids=[uuid4()]))
    try:
        services.questions.confirm_assignment(assignment.assignment_id)
    except BackendServiceError as exc:
        assert exc.error.code is ErrorCode.VALIDATION_ERROR
    else:
        raise AssertionError("应拒绝不存在的题目")
    assert services.questions.get_assignment(assignment.assignment_id).status is AssignmentStatus.DRAFT


def test_demo_project_is_explicit_isolated_and_resettable(services):
    before = services.projects.list_projects().total
    demo = services.projects.load_demo_project()
    classes = services.projects.list_classes(demo.id)
    assert demo.is_demo
    assert len(classes) == 1 and classes[0].student_count == 3
    services.projects.set_context(SetContextRequest(project_id=demo.id, course_id="python-functions-101", class_id=classes[0].id))
    assert services.questions.list_questions(QuestionQuery()).total == 8
    assert len(services.questions.list_assignments(demo.id)) == 3
    assert services.projects.list_projects().total == before + 1
    services.projects.reset_demo_project()
    assert services.projects.list_projects().total == before
