from __future__ import annotations

from pathlib import Path
from threading import get_ident

from backend import ApplicationContainer
from shared.enums import TaskKind, TaskState
from shared.models import SetContextRequest


def test_task_context_is_snapshot_and_persists(services):
    services.projects.set_context(SetContextRequest(course_id="python-functions-101"))
    original = services.projects.get_context()
    handle = services.tasks.create(TaskKind.EXPORT, "导出", context=original)
    services.projects.set_context(SetContextRequest(course_id="c-programming-101"))
    task = services.tasks.get(handle.task_id)
    assert task.context.course_id == "python-functions-101"
    assert services.projects.get_context().course_id == "c-programming-101"


def test_cancel_preserves_completed_items_as_partial(services):
    handle = services.tasks.create(TaskKind.GRADING, "批改", total=5)
    services.tasks.update_progress(handle.task_id, 2, 5)
    services.tasks.cancel(handle.task_id)
    task = services.tasks.get(handle.task_id)
    assert task.state is TaskState.PARTIAL
    assert task.progress.completed == 2


def test_failed_runner_is_isolated_and_retryable(services):
    attempts = []

    def runner(_event):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("boom")
        return "result-id"

    handle = services.tasks.submit(TaskKind.BACKUP, "备份", runner)
    failed = services.tasks.get(handle.task_id)
    assert failed.state is TaskState.FAILED
    assert failed.error is not None
    services.tasks.retry(handle.task_id)
    succeeded = services.tasks.get(handle.task_id)
    assert succeeded.state is TaskState.SUCCEEDED
    assert succeeded.retry_count == 1
    assert succeeded.result_ref == "result-id"


def test_idempotency_key_returns_same_task(services):
    first = services.tasks.create(TaskKind.EXPORT, "导出", idempotency_key="same-export")
    second = services.tasks.create(TaskKind.EXPORT, "导出", idempotency_key="same-export")
    assert first.task_id == second.task_id


def test_idempotent_submit_does_not_run_succeeded_task_twice(services):
    runs = []

    first = services.tasks.submit(
        TaskKind.EXPORT,
        "导出",
        lambda _event: runs.append(1),
        idempotency_key="one-export",
    )
    second = services.tasks.submit(
        TaskKind.EXPORT,
        "导出",
        lambda _event: runs.append(2),
        idempotency_key="one-export",
    )

    assert second.task_id == first.task_id
    assert services.tasks.get(first.task_id).state is TaskState.SUCCEEDED
    assert runs == [1]


def test_successful_runner_completes_declared_progress(services):
    handle = services.tasks.submit(TaskKind.EXPORT, "导出", lambda _event: None, total=3)

    task = services.tasks.get(handle.task_id)
    assert task.state is TaskState.SUCCEEDED
    assert task.progress.completed == 3
    assert task.progress.total == 3


def test_async_task_uses_thread_local_session(tmp_path: Path):
    main_thread = get_ident()
    container = ApplicationContainer(data_dir=tmp_path / "async-app", asynchronous_tasks=True)
    try:
        worker_threads = []

        def runner(_event):
            worker_threads.append(get_ident())
            return "done"

        handle = container.tasks.submit(TaskKind.BACKUP, "后台任务", runner)
        task = container.tasks.wait(handle.task_id, timeout=5)

        assert task is not None
        assert task.state is TaskState.SUCCEEDED
        assert task.result_ref == "done"
        assert worker_threads and worker_threads[0] != main_thread
    finally:
        container.close()
