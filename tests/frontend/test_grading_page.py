from shared.enums import ApiAvailability, AssignmentStatus
from shared.models import ConfirmScoresRequest, CreateAssignmentRequest


def _make_assignment(services):
    assignment = services.questions.create_assignment(
        CreateAssignmentRequest(title="函数基础练习"))
    return services.questions.confirm_assignment(assignment.assignment_id)


def test_assignment_confirm_creates_immutable_snapshots(services):
    assignment = _make_assignment(services)
    assert assignment.status is AssignmentStatus.CONFIRMED
    assert len(assignment.question_snapshots) == 8
    types = [s.type.value for s in assignment.question_snapshots]
    assert types.count("single_choice") == 2
    assert types.count("fill_blank") == 2
    assert types.count("short_answer") == 2
    assert types.count("python_code") == 2


def test_ai_buttons_disabled_when_not_configured(qtbot, app_state, services):
    from frontend.pages.grading import GradingPage
    page = GradingPage(app_state, services)
    qtbot.addWidget(page)
    assert not page.llm_button.isEnabled()
    assert "未配置" in page.llm_button.toolTip() or "不可用" in page.llm_button.toolTip()


def test_ai_buttons_enabled_when_available(qtbot, app_state, services):
    from frontend.pages.grading import GradingPage
    from shared.events import API_STATUS_CHANGED
    from shared.events.base import ApiStatusChangedPayload
    services.bus.publish(API_STATUS_CHANGED, ApiStatusChangedPayload(
        status=ApiAvailability.AVAILABLE, reason_code=None))
    page = GradingPage(app_state, services)
    qtbot.addWidget(page)
    assert page.llm_button.isEnabled()


def test_lesson_plan_generate_blocked_without_ai(qtbot, app_state, services):
    from frontend.pages.lesson_plan import LessonPlanPage
    page = LessonPlanPage(app_state, services)
    qtbot.addWidget(page)
    assert not page.generate_button.isEnabled()
