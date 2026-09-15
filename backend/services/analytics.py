"""Analytics derived exclusively from immutable snapshots and teacher finals."""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID, uuid4

from sqlalchemy import select

from shared.enums import ScoreSource, SubmissionPolicy
from shared.models import (
    Recommendation,
    RecommendationEvidence,
    RecommendationQuery,
    RecommendationScope,
    RecommendationStatus,
    TrendPoint,
    TrendQuery,
    TrendResult,
)

from backend.db.models import (
    Assignment as AssignmentRow,
    AssignmentSnapshot,
    ClassInfo as ClassRow,
    RecommendationRecord,
    Score as ScoreRow,
    Submission as SubmissionRow,
)
from backend.errors import not_found
from backend.services.base import ServiceBase, context_from_json
from backend.utils import iso_time, json_dumps, json_loads, now_utc


class AnalyticsService(ServiceBase):
    def __init__(self, session_factory, project_service, *, read_only: bool = False) -> None:
        super().__init__(session_factory, read_only=read_only)
        self._projects = project_service

    @staticmethod
    def _select_attempts(
        rows: list[tuple[ScoreRow, SubmissionRow]],
        policy: str,
    ) -> list[tuple[ScoreRow, SubmissionRow]]:
        grouped: dict[tuple[str, str], list[tuple[ScoreRow, SubmissionRow]]] = defaultdict(list)
        for score, submission in rows:
            grouped[(submission.student_id, submission.question_id)].append((score, submission))
        selected: list[tuple[ScoreRow, SubmissionRow]] = []
        for attempts in grouped.values():
            if policy == SubmissionPolicy.HIGHEST.value:
                chosen = max(attempts, key=lambda item: (float(item[0].score), item[1].attempt_no))
            else:
                # teacher_selected has no separate selector in the v1 contract;
                # latest is the deterministic fallback until that field exists.
                chosen = max(attempts, key=lambda item: item[1].attempt_no)
            selected.append(chosen)
        return selected

    def _calculate(self, query: TrendQuery) -> tuple[TrendResult, dict[str, list[float]]]:
        context = self._projects.get_context()
        if context.project_id is None:
            return TrendResult(), {}
        with self.session() as session:
            if query.class_id is not None:
                selected_class = session.get(ClassRow, str(query.class_id))
                if selected_class is None or selected_class.deleted_at is not None or selected_class.project_id != str(context.project_id):
                    raise not_found("当前项目中的班级", query.class_id)
            assignments = session.execute(
                select(AssignmentRow)
                .where(
                    AssignmentRow.project_id == str(context.project_id),
                    AssignmentRow.deleted_at.is_(None),
                )
                .order_by(AssignmentRow.confirmed_at, AssignmentRow.created_at)
            ).scalars().all()
            points: list[TrendPoint] = []
            knowledge_scores: dict[str, list[float]] = defaultdict(list)
            for assignment in assignments:
                assignment_context = context_from_json(assignment.context_json)
                if query.class_id is not None and (assignment_context is None or assignment_context.class_id != query.class_id):
                    continue
                if assignment.submission_policy == SubmissionPolicy.PRACTICE_ONLY.value:
                    continue
                snapshots = {
                    row.question_id: row
                    for row in session.execute(
                        select(AssignmentSnapshot).where(AssignmentSnapshot.assignment_id == assignment.id)
                    ).scalars().all()
                }
                final_rows = session.execute(
                    select(ScoreRow, SubmissionRow)
                    .join(SubmissionRow, SubmissionRow.id == ScoreRow.submission_id)
                    .where(
                        ScoreRow.assignment_id == assignment.id,
                        ScoreRow.source == ScoreSource.TEACHER_FINAL.value,
                    )
                ).all()
                selected_rows = self._select_attempts(final_rows, assignment.submission_policy)
                if query.student_id:
                    selected_rows = [item for item in selected_rows if item[1].student_id == query.student_id]

                totals: dict[str, float] = defaultdict(float)
                maxima: dict[str, float] = defaultdict(float)
                for score, submission in selected_rows:
                    snapshot = snapshots.get(submission.question_id)
                    metadata = json_loads(snapshot.metadata_json, {}) if snapshot else {}
                    knowledge_ids = [str(value) for value in metadata.get("knowledge_ids", [])]
                    if query.knowledge_id and query.knowledge_id not in knowledge_ids:
                        continue
                    score_value = float(score.score)
                    max_score = max(float(score.max_score), 0.0)
                    totals[submission.student_id] += score_value
                    maxima[submission.student_id] += max_score
                    if max_score > 0:
                        for knowledge_id in knowledge_ids:
                            knowledge_scores[knowledge_id].append(score_value / max_score)
                if not totals:
                    continue
                points.append(
                    TrendPoint(
                        assignment_id=UUID(assignment.id),
                        assignment_title=assignment.title,
                        submitted_at=iso_time(assignment.confirmed_at or assignment.created_at),
                        average_score=round(sum(totals.values()) / len(totals), 3),
                        max_score=round(max(maxima.values()), 3),
                        student_count=len(totals),
                    )
                )
            weak = [
                knowledge_id
                for knowledge_id, values in sorted(
                    knowledge_scores.items(),
                    key=lambda item: sum(item[1]) / len(item[1]) if item[1] else 1.0,
                )
                if values and sum(values) / len(values) < 0.6
            ]
            return TrendResult(points=points, weak_knowledge=weak), dict(knowledge_scores)

    def get_trend(self, query: TrendQuery) -> TrendResult:
        return self._calculate(query)[0]

    def get_recommendations(self, query: RecommendationQuery) -> list[Recommendation]:
        context = self._projects.get_context()
        if context.project_id is None:
            return []
        trend, knowledge_scores = self._calculate(TrendQuery(class_id=query.class_id))
        scope = query.scope or RecommendationScope.CLASS
        target_id = str(query.class_id or context.project_id)
        generated_at = now_utc()
        drafts = []
        for knowledge_id in trend.weak_knowledge:
            values = knowledge_scores[knowledge_id]
            mastery = round(sum(values) / len(values), 4)
            evidence = RecommendationEvidence(
                knowledge_id=knowledge_id,
                mastery=mastery,
                sample_size=len(values),
            )
            drafts.append(
                Recommendation(
                    recommendation_id=uuid4(),
                    scope=scope,
                    target_id=target_id,
                    text=f"建议优先复习“{knowledge_id}”，再完成针对性练习。",
                    evidence=[evidence],
                    source="analytics_rule",
                    status=RecommendationStatus.DRAFT,
                    generated_at=iso_time(generated_at),
                )
            )
        if self.read_only or not drafts:
            return drafts

        with self.session(write=True) as session:
            existing_rows = session.execute(
                select(RecommendationRecord).where(
                    RecommendationRecord.project_id == str(context.project_id),
                    RecommendationRecord.target_id == target_id,
                    RecommendationRecord.scope == scope.value,
                    RecommendationRecord.status == RecommendationStatus.DRAFT.value,
                )
            ).scalars().all()
            by_knowledge: dict[str, RecommendationRecord] = {}
            for row in existing_rows:
                row_evidence = json_loads(row.evidence_json, [])
                if row_evidence and isinstance(row_evidence[0], dict):
                    knowledge_id = row_evidence[0].get("knowledge_id")
                    if isinstance(knowledge_id, str):
                        by_knowledge[knowledge_id] = row
            result: list[Recommendation] = []
            for draft in drafts:
                knowledge_id = draft.evidence[0].knowledge_id
                row = by_knowledge.get(knowledge_id)
                if row is None:
                    row = RecommendationRecord(
                        id=str(draft.recommendation_id),
                        project_id=str(context.project_id),
                        class_id=str(query.class_id) if query.class_id else None,
                        scope=scope.value,
                        target_id=target_id,
                        text=draft.text,
                        evidence_json=json_dumps([item.model_dump(mode="json") for item in draft.evidence]),
                        source=draft.source,
                        status=draft.status.value,
                        generated_at=generated_at,
                    )
                    session.add(row)
                else:
                    row.text = draft.text
                    row.evidence_json = json_dumps([item.model_dump(mode="json") for item in draft.evidence])
                    row.generated_at = generated_at
                session.flush()
                result.append(draft.model_copy(update={"recommendation_id": UUID(row.id)}))
            return result
