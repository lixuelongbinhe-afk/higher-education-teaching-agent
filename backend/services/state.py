"""业务状态机。"""

from __future__ import annotations

from shared.enums import AssignmentStatus, PluginState, TaskState

from backend.errors import conflict


ASSIGNMENT_TRANSITIONS: dict[AssignmentStatus, set[AssignmentStatus]] = {
    AssignmentStatus.DRAFT: {AssignmentStatus.CONFIRMED},
    AssignmentStatus.CONFIRMED: {AssignmentStatus.ASSIGNED, AssignmentStatus.GRADING, AssignmentStatus.ARCHIVED},
    AssignmentStatus.ASSIGNED: {AssignmentStatus.GRADING, AssignmentStatus.ARCHIVED},
    AssignmentStatus.GRADING: {AssignmentStatus.REVIEW_PENDING, AssignmentStatus.ARCHIVED},
    AssignmentStatus.REVIEW_PENDING: {AssignmentStatus.COMPLETED, AssignmentStatus.GRADING, AssignmentStatus.ARCHIVED},
    AssignmentStatus.COMPLETED: {AssignmentStatus.ARCHIVED},
    AssignmentStatus.ARCHIVED: set(),
}

TASK_TRANSITIONS: dict[TaskState, set[TaskState]] = {
    TaskState.QUEUED: {TaskState.RUNNING, TaskState.CANCELLED},
    TaskState.RUNNING: {TaskState.PAUSED, TaskState.CANCELLING, TaskState.SUCCEEDED, TaskState.FAILED, TaskState.PARTIAL},
    TaskState.PAUSED: {TaskState.QUEUED, TaskState.CANCELLING, TaskState.CANCELLED, TaskState.PARTIAL},
    TaskState.CANCELLING: {TaskState.CANCELLED, TaskState.PARTIAL},
    TaskState.CANCELLED: {TaskState.QUEUED},
    TaskState.SUCCEEDED: set(),
    TaskState.FAILED: {TaskState.QUEUED},
    TaskState.PARTIAL: {TaskState.QUEUED},
}


def ensure_assignment_transition(current: AssignmentStatus | str, target: AssignmentStatus | str) -> None:
    current_value, target_value = AssignmentStatus(current), AssignmentStatus(target)
    if target_value not in ASSIGNMENT_TRANSITIONS[current_value]:
        raise conflict("作业状态转换不合法。", {"current": current_value.value, "target": target_value.value})


def ensure_task_transition(current: TaskState | str, target: TaskState | str) -> None:
    current_value, target_value = TaskState(current), TaskState(target)
    if target_value not in TASK_TRANSITIONS[current_value]:
        raise conflict("任务状态转换不合法。", {"current": current_value.value, "target": target_value.value})
