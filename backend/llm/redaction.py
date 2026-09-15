"""模型请求脱敏。"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any


_API_KEY = re.compile(r"(?i)(sk-[A-Za-z0-9_-]{8,}|api[_-]?key\s*[:=]\s*[^\s,;]+)")
_STUDENT_NUMBER = re.compile(r"(?<!\w)(?:学号\s*[:：]?\s*)?[A-Z]?\d{6,20}(?!\w)")
_NAME_FIELD = re.compile(r"(?i)(姓名|学生姓名|教师姓名)\s*[:：]\s*[^,，;；\n]+")


def redact_text(text: str, *, sensitive_values: Iterable[str] = ()) -> str:
    result = text
    for value in sensitive_values:
        if value:
            result = result.replace(value, "[已脱敏]")
    result = _API_KEY.sub("[已脱敏]", result)
    result = _NAME_FIELD.sub(lambda match: f"{match.group(1)}：[已脱敏]", result)
    result = _STUDENT_NUMBER.sub("[匿名编号]", result)
    return result


def redact_messages(messages: list[dict[str, Any]], *, sensitive_values: Iterable[str] = ()) -> list[dict[str, str]]:
    return [{"role": str(message.get("role", "user")), "content": redact_text(str(message.get("content", "")), sensitive_values=sensitive_values)} for message in messages]
