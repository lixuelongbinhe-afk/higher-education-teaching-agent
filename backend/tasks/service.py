"""可持久化任务中心。

任务记录写入 SQLite，内存中的 runner 只负责当前进程执行；重启后仍可
查询任务状态和上下文快照。事件仅作通知，前端可随时重新读取数据库。
"""

from __future__ import annotations

import inspect
import logging
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from threading import Event, RLock
from typing import Any, Callable
from uuid import UUID, uuid4

from sqlalchemy import select

from shared.enums import ErrorCode, TaskKind, TaskPriority, TaskState
from shared.events import EventBus
from shared.events.base import TASK_UPDATED, TaskUpdatedPayload
from shared.models import ContextSnapshot, ServiceError, TaskHandle, TaskProgress, TaskSummary

from backend.db.models import TaskRecord
from backend.errors import BackendServiceError, make_error, not_found
from backend.services.base import ServiceBase, context_from_json, context_json
from backend.utils import json_dumps, json_loads

logger = logging.getLogger("higher_education_teaching_agent.tasks")

Runner = Callable[..., Any]


class TaskService(ServiceBase):
    def __init__(
        self,
        session_factory,
        bus: EventBus,
        *,
        read_only: bool = False,
        asynchronous: bool = False,
        max_workers: int = 3,
    ) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._bus = bus
        self._asynchronous = asynchronous
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="teaching-task")
        self._runners: dict[UUID, Runner] = {}
        self._cancel_events: dict[UUID, Event] = {}
        self._futures: dict[UUID, Future] = {}
        self._transient_tasks: dict[UUID, TaskSummary] = {}
        self._transient_idempotency: dict[str, UUID] = {}
        self._lock = RLock()

    def close(self, *, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=False)

    def create(
        self,
        kind: TaskKind,
        title: str,
        plugin_id: str | None = None,
        context: ContextSnapshot | None = None,
        *,
        total: int = 0,
        request_count: int = 0,
        priority: TaskPriority = TaskPriority.NORMAL,
        idempotency_key: str | None = None,
    ) -> TaskHandle:
        """只创建 queued 任务；服务在需要时随后调用 ``run``。"""
        if self.read_only:
            return self._create_transient(
                kind,
                title,
                plugin_id,
                context,
                total=total,
                request_count=request_count,
                priority=priority,
                idempotency_key=idempotency_key,
            )
        task_id = uuid4()
        record = TaskRecord(
            id=str(task_id),
            kind=kind.value,
            title=title,
            plugin_id=plugin_id,
            context_json=context_json(context),
            state=TaskState.QUEUED.value,
            total=max(0, total),
            request_count=max(0, request_count),
            priority=priority.value,
            idempotency_key=idempotency_key,
        )
        with self.session(write=True) as session:
            if idempotency_key:
                existing = session.execute(select(TaskRecord).where(TaskRecord.idempotency_key == idempotency_key)).scalars().one_or_none()
                if existing is not None:
                    return TaskHandle(task_id=UUID(existing.id), kind=TaskKind(existing.kind), state=TaskState(existing.state))
            session.add(record)
        self._cancel_events[task_id] = Event()
        self._emit(record)
        return TaskHandle(task_id=task_id, kind=kind, state=TaskState.QUEUED)

    def _create_transient(
        self,
        kind: TaskKind,
        title: str,
        plugin_id: str | None,
        context: ContextSnapshot | None,
        *,
        total: int,
        request_count: int,
        priority: TaskPriority,
        idempotency_key: str | None,
    ) -> TaskHandle:
        """Create an in-memory task for recovery-mode reads and exports."""
        with self._lock:
            if idempotency_key:
                existing_id = self._transient_idempotency.get(idempotency_key)
                existing = self._transient_tasks.get(existing_id) if existing_id else None
                if existing is not None:
                    return TaskHandle(task_id=existing.task_id, kind=existing.kind, state=existing.state)
            task_id = uuid4()
            summary = TaskSummary(
                task_id=task_id,
                kind=kind,
                title=title,
                plugin_id=plugin_id,
                context=context.model_copy(deep=True) if context else None,
                state=TaskState.QUEUED,
                progress=TaskProgress(total=max(0, total)),
                request_count=max(0, request_count),
                priority=priority,
            )
            self._transient_tasks[task_id] = summary
            if idempotency_key:
                self._transient_idempotency[idempotency_key] = task_id
            self._cancel_events[task_id] = Event()
        self._emit_summary(summary)
        return TaskHandle(task_id=task_id, kind=kind, state=TaskState.QUEUED)

    def submit(
        self,
        kind: TaskKind,
        title: str,
        runner: Runner,
        plugin_id: str | None = None,
        context: ContextSnapshot | None = None,
        *,
        total: int = 0,
        request_count: int = 0,
        priority: TaskPriority = TaskPriority.NORMAL,
        idempotency_key: str | None = None,
    ) -> TaskHandle:
        handle = self.create(
            kind,
            title,
            plugin_id,
            context,
            total=total,
            request_count=request_count,
            priority=priority,
            idempotency_key=idempotency_key,
        )
        if handle.state in {TaskState.RUNNING, TaskState.SUCCEEDED}:
            return handle
        with self._lock:
            self._runners[handle.task_id] = runner
        if self._asynchronous:
            self._futures[handle.task_id] = self._executor.submit(self._run, handle.task_id, runner)
        else:
            self._run(handle.task_id, runner)
        return handle

    def register_runner(self, task_id: UUID, runner: Runner) -> None:
        """为需要先创建句柄再绑定领域 ID 的任务注册执行函数。"""
        with self._lock:
            self._runners[task_id] = runner

    def start(self, task_id: UUID) -> None:
        runner = self._runners.get(task_id)
        if runner is None:
            raise not_found("任务执行器", task_id)
        if self._asynchronous:
            self._futures[task_id] = self._executor.submit(self._run, task_id, runner)
        else:
            self._run(task_id, runner)

    def _call_runner(self, runner: Runner, cancel_event: Event) -> Any:
        try:
            signature = inspect.signature(runner)
            if signature.parameters:
                return runner(cancel_event)
        except (TypeError, ValueError):
            pass
        return runner()

    def _run(self, task_id: UUID, runner: Runner) -> None:
        if self._is_cancel_requested(task_id):
            self._set_state(task_id, TaskState.CANCELLED)
            return
        self._set_state(task_id, TaskState.RUNNING)
        try:
            result = self._call_runner(runner, self._cancel_events.setdefault(task_id, Event()))
            if self._is_cancel_requested(task_id):
                current = self.get(task_id)
                state = TaskState.PARTIAL if current and current.progress.completed else TaskState.CANCELLED
                self._set_state(task_id, state)
            else:
                result_ref = result if isinstance(result, str) else None
                current = self.get(task_id)
                completed = current.progress.total if current and current.progress.total else None
                self._set_state(
                    task_id,
                    TaskState.SUCCEEDED,
                    result_ref=result_ref,
                    completed=completed,
                )
        except BackendServiceError as exc:
            self._set_state(task_id, TaskState.FAILED, error=exc.error)
        except Exception as exc:  # noqa: BLE001 - 任务隔离，不能拖垮主程序
            logger.exception("任务执行失败 task_id=%s", task_id)
            self._set_state(
                task_id,
                TaskState.FAILED,
                error=make_error(
                    ErrorCode.VALIDATION_ERROR,
                    "任务执行失败，请查看任务详情后重试。",
                    {"exception": type(exc).__name__},
                ),
            )

    def _is_cancel_requested(self, task_id: UUID) -> bool:
        event = self._cancel_events.get(task_id)
        return event.is_set() if event else False

    def _set_state(
        self,
        task_id: UUID,
        state: TaskState,
        *,
        error: ServiceError | None = None,
        result_ref: str | None = None,
        completed: int | None = None,
        total: int | None = None,
    ) -> None:
        if self.read_only:
            with self._lock:
                current = self._transient_tasks.get(task_id)
                if current is None:
                    return
                progress = current.progress.model_copy(
                    update={
                        "completed": max(0, completed) if completed is not None else current.progress.completed,
                        "total": max(0, total) if total is not None else current.progress.total,
                    }
                )
                snapshot = current.model_copy(
                    update={
                        "state": state,
                        "progress": progress,
                        "error": error,
                        "result_ref": result_ref if result_ref is not None else current.result_ref,
                    }
                )
                self._transient_tasks[task_id] = snapshot
            self._emit_summary(snapshot)
            return
        with self.session(write=True) as session:
            record = session.get(TaskRecord, str(task_id))
            if record is None:
                return
            record.state = state.value
            if completed is not None:
                record.completed = max(0, completed)
            if total is not None:
                record.total = max(0, total)
            if result_ref is not None:
                record.result_ref = result_ref
            record.error_json = json_dumps(error.model_dump(mode="json")) if error else None
            session.flush()
            snapshot = self._to_summary(record)
        self._emit_summary(snapshot)

    def update_progress(self, task_id: UUID, completed: int, total: int | None = None, *, request_count: int | None = None) -> None:
        if self.read_only:
            with self._lock:
                current = self._transient_tasks.get(task_id)
                if current is None:
                    raise not_found("任务", task_id)
                progress = current.progress.model_copy(
                    update={
                        "completed": max(0, completed),
                        "total": max(0, total) if total is not None else current.progress.total,
                    }
                )
                snapshot = current.model_copy(
                    update={
                        "progress": progress,
                        "request_count": max(0, request_count) if request_count is not None else current.request_count,
                    }
                )
                self._transient_tasks[task_id] = snapshot
            self._emit_summary(snapshot)
            return
        with self.session(write=True) as session:
            record = session.get(TaskRecord, str(task_id))
            if record is None:
                raise not_found("任务", task_id)
            record.completed = max(0, completed)
            if total is not None:
                record.total = max(0, total)
            if request_count is not None:
                record.request_count = max(0, request_count)
            session.flush()
            snapshot = self._to_summary(record)
        self._emit_summary(snapshot)

    def finish(self, task_id: UUID, state: TaskState = TaskState.SUCCEEDED, completed: int = 1, total: int = 1) -> None:
        """兼容前端测试/宿主适配器的显式完成入口。"""
        self._set_state(task_id, state, completed=completed, total=total)

    def get(self, task_id: UUID) -> TaskSummary | None:
        with self._lock:
            transient = self._transient_tasks.get(task_id)
            if transient is not None:
                return transient.model_copy(deep=True)
        with self.session() as session:
            record = session.get(TaskRecord, str(task_id))
            return self._to_summary(record) if record else None

    def list_tasks(self, active_only: bool = False) -> list[TaskSummary]:
        active_states = {
            TaskState.QUEUED,
            TaskState.RUNNING,
            TaskState.PAUSED,
            TaskState.CANCELLING,
        }
        with self.session() as session:
            statement = select(TaskRecord).order_by(TaskRecord.created_at.desc())
            if active_only:
                statement = statement.where(TaskRecord.state.in_([state.value for state in active_states]))
            persisted = [self._to_summary(row) for row in session.execute(statement).scalars().all()]
        with self._lock:
            transient = list(reversed(self._transient_tasks.values()))
        if active_only:
            transient = [task for task in transient if task.state in active_states]
        transient_ids = {task.task_id for task in transient}
        return [task.model_copy(deep=True) for task in transient] + [task for task in persisted if task.task_id not in transient_ids]

    def cancel(self, task_id: UUID) -> None:
        task = self.get(task_id)
        if task is None:
            raise not_found("任务", task_id)
        if task.state not in (TaskState.QUEUED, TaskState.RUNNING, TaskState.PAUSED, TaskState.CANCELLING):
            return
        self._cancel_events.setdefault(task_id, Event()).set()
        if task.state == TaskState.QUEUED or not self._asynchronous:
            state = TaskState.PARTIAL if task.progress.completed else TaskState.CANCELLED
            self._set_state(task_id, state)
        else:
            self._set_state(task_id, TaskState.CANCELLING)

    def resume(self, task_id: UUID) -> TaskHandle:
        task = self.get(task_id)
        if task is None:
            raise not_found("任务", task_id)
        runner = self._runners.get(task_id)
        self._cancel_events[task_id] = Event()
        self._set_state(task_id, TaskState.QUEUED)
        if runner is not None:
            if self._asynchronous:
                self._futures[task_id] = self._executor.submit(self._run, task_id, runner)
            else:
                self._run(task_id, runner)
        return TaskHandle(task_id=task_id, kind=task.kind, state=TaskState.QUEUED)

    def retry(self, task_id: UUID) -> TaskHandle:
        task = self.get(task_id)
        if task is None:
            raise not_found("任务", task_id)
        runner = self._runners.get(task_id)
        if self.read_only and task_id in self._transient_tasks:
            with self._lock:
                snapshot = task.model_copy(
                    update={
                        "retry_count": task.retry_count + 1,
                        "state": TaskState.QUEUED,
                        "error": None,
                        "progress": task.progress.model_copy(update={"completed": 0}),
                    }
                )
                self._transient_tasks[task_id] = snapshot
        else:
            with self.session(write=True) as session:
                record = session.get(TaskRecord, str(task_id))
                record.retry_count += 1
                record.state = TaskState.QUEUED.value
                record.error_json = None
                record.completed = 0
                session.flush()
                snapshot = self._to_summary(record)
        self._cancel_events[task_id] = Event()
        self._emit_summary(snapshot)
        if runner is not None:
            if self._asynchronous:
                self._futures[task_id] = self._executor.submit(self._run, task_id, runner)
            else:
                self._run(task_id, runner)
        return TaskHandle(task_id=task_id, kind=task.kind, state=TaskState.QUEUED)

    def wait(self, task_id: UUID, timeout: float | None = None) -> TaskSummary | None:
        future = self._futures.get(task_id)
        if future is not None:
            try:
                future.result(timeout=timeout)
            except FutureTimeoutError:
                return self.get(task_id)
        return self.get(task_id)

    @staticmethod
    def _to_summary(record: TaskRecord | None) -> TaskSummary | None:
        if record is None:
            return None
        raw_error = json_loads(record.error_json, None)
        error = ServiceError.model_validate(raw_error) if isinstance(raw_error, dict) else None
        return TaskSummary(
            task_id=UUID(record.id),
            kind=TaskKind(record.kind),
            title=record.title,
            plugin_id=record.plugin_id,
            context=context_from_json(record.context_json),
            state=TaskState(record.state),
            progress=TaskProgress(completed=record.completed, total=record.total, unit=record.unit),
            request_count=record.request_count,
            retry_count=record.retry_count,
            priority=TaskPriority(record.priority),
            error=error,
            result_ref=record.result_ref,
        )

    def _emit(self, record: TaskRecord) -> None:
        summary = self._to_summary(record)
        if summary is not None:
            self._emit_summary(summary)

    def _emit_summary(self, summary: TaskSummary) -> None:
        self._bus.publish(
            TASK_UPDATED,
            TaskUpdatedPayload(task_id=summary.task_id, state=summary.state, progress=summary.progress),
        )
