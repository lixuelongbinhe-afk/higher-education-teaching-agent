from uuid import uuid4

from shared.enums import TaskKind, TaskState


def _make_task(services, title="任务"):
    return services.tasks.create(TaskKind.AI_GENERATION, title)


def test_task_center_lists_tasks(qtbot, app_state, services):
    from frontend.tasks import TaskCenterPage
    _make_task(services, "生成教案")
    page = TaskCenterPage(app_state, services)
    qtbot.addWidget(page)
    assert page.table.rowCount() == 1
    assert page.table.item(0, 0).text() == "生成教案"


def test_cancel_queued_task(qtbot, app_state, services):
    handle = _make_task(services)
    services.tasks.cancel(handle.task_id)
    task = services.tasks.list_tasks()[0]
    assert task.state is TaskState.CANCELLED


def test_cancel_with_completed_items_gives_partial(qtbot, app_state, services):
    handle = _make_task(services)
    task = services.tasks.list_tasks()[0]
    task.progress.completed = 2
    task.progress.total = 5
    services.tasks.cancel(handle.task_id)
    assert task.state is TaskState.PARTIAL
    assert task.progress.completed == 2  # 已完成项保留


def test_retry_increments_count_and_requeues(qtbot, app_state, services):
    handle = _make_task(services)
    services.tasks.finish(handle.task_id, TaskState.FAILED)
    services.tasks.retry(handle.task_id)
    task = services.tasks.list_tasks()[0]
    assert task.state is TaskState.QUEUED
    assert task.retry_count == 1


def test_task_center_progress_summary(qtbot, app_state, services):
    from frontend.tasks import TaskCenterPage
    handle = _make_task(services)
    task = services.tasks.list_tasks()[0]
    task.progress.completed = 2
    task.progress.total = 4
    page = TaskCenterPage(app_state, services)
    qtbot.addWidget(page)
    assert page.progress_bar.isVisibleTo(page) or page.progress_bar.maximum() == 4
    assert page.progress_bar.maximum() == 4
    assert page.progress_bar.value() == 2


def test_task_event_triggers_reload(qtbot, app_state, services):
    from frontend.tasks import TaskCenterPage
    page = TaskCenterPage(app_state, services)
    qtbot.addWidget(page)
    assert page.table.rowCount() == 0
    _make_task(services, "导出 Word")
    assert page.table.rowCount() == 1
