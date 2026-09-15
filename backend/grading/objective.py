"""客观题评分规则。"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from shared.enums import QuestionType, SelectionScoring


def normalize_answer(value: Any, *, case_sensitive: bool = False, strip_spaces: bool = True) -> str:
    text = unicodedata.normalize("NFKC", "" if value is None else str(value)).strip()
    if strip_spaces:
        text = re.sub(r"\s+", "", text)
    return text if case_sensitive else text.casefold()


def _keys(answer: Any) -> set[str]:
    if isinstance(answer, dict):
        answer = answer.get("keys", answer.get("key", []))
    if isinstance(answer, str):
        return {part for part in re.split(r"[,，、\s]+", answer.upper()) if part}
    if isinstance(answer, (list, tuple, set)):
        return {str(part).strip().upper() for part in answer}
    return set()


def grade_objective_answer(
    question_type: QuestionType | str,
    expected: Any,
    actual: Any,
    max_score: float,
    *,
    selection_scoring: SelectionScoring | str = SelectionScoring.EXACT,
    case_sensitive: bool = False,
    accepted_answers: list[str] | None = None,
) -> tuple[float, list[dict[str, str]]]:
    """返回分数和可追溯证据，不写数据库。"""
    question_type = QuestionType(question_type)
    evidence: list[dict[str, str]] = []
    score = 0.0
    if question_type in (QuestionType.SINGLE_CHOICE, QuestionType.MULTIPLE_CHOICE):
        expected_keys = _keys(expected)
        actual_keys = _keys(actual)
        if question_type is QuestionType.SINGLE_CHOICE or SelectionScoring(selection_scoring) is SelectionScoring.EXACT:
            score = max_score if actual_keys == expected_keys else 0.0
        else:
            # 多选 partial：每个正确选择均分，任何错误选择扣除同等比例，最低为 0。
            if expected_keys:
                score = max(0.0, max_score * (len(actual_keys & expected_keys) - len(actual_keys - expected_keys)) / len(expected_keys))
        evidence.append({"kind": "answer_match", "label": "expected", "value": ",".join(sorted(expected_keys))})
        evidence.append({"kind": "answer_match", "label": "actual", "value": ",".join(sorted(actual_keys))})
    elif question_type is QuestionType.FILL_BLANK:
        candidates = accepted_answers or []
        if isinstance(expected, dict):
            candidates = candidates or [str(expected.get("text", ""))]
            candidates.extend(str(item) for item in expected.get("accepted", []))
        else:
            candidates = candidates or [str(expected)]
        actual_norm = normalize_answer(actual, case_sensitive=case_sensitive)
        if any(actual_norm == normalize_answer(item, case_sensitive=case_sensitive) for item in candidates):
            score = max_score
        evidence.append({"kind": "accepted_answers", "label": "count", "value": str(len(candidates))})
    return round(max(0.0, min(max_score, score)), 3), evidence
