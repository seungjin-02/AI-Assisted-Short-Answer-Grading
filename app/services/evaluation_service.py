from dataclasses import asdict
from datetime import UTC, datetime
from uuid import uuid4

from app.schemas import CriterionReview, GradeInput, GradePrediction, GradeRecord, GradeReview
from app.services.grading_service import GradeModelResult, required_condition_ids
from core.main import evaluate_event
from core.step01_DecisionEvent import CriterionAssessment, DecisionEvent, GradingContext

def evaluate_grade(request_id: str, answer: GradeInput, model_result: GradeModelResult) -> GradeRecord:
    output = model_result.prediction
    condition_ids = required_condition_ids(answer)
    model_assessments = {item.criterion_id: item for item in output.assessments}
    assessments: list[CriterionAssessment] = []
    criterion_reviews: list[CriterionReview] = []

    for criterion_id, text in zip(condition_ids, answer.required_conditions, strict=True):
        item = model_assessments[criterion_id]
        quote_found = None

        if item.status in {"satisfied", "contradicted"}:
            quote = item.quote
            quote_found = bool(quote and quote.strip() and quote in answer.student_answer)

        assessment = CriterionAssessment(
            criterion_id=criterion_id,
            status=item.status,
            quote_found=quote_found,
        )
        assessments.append(assessment)
        criterion_reviews.append(
            CriterionReview(
                **assessment.model_dump(),
                criterion_text=text,
                quote=item.quote,
            )
        )

    event = DecisionEvent(
        event_id=str(uuid4()),
        decision_type=output.decision_type,
        confidence=output.confidence,
        grading=GradingContext(
            required_condition_ids=condition_ids,
            assessments=tuple(assessments),
        ),
    )
    alert = evaluate_event(event)

    return GradeRecord(
        request_id=request_id,
        event_id=alert.event_id,
        created_at=datetime.now(UTC),
        prediction=GradePrediction(
            decision_type=output.decision_type,
            confidence=output.confidence,
            reason=output.reason,
        ),
        review=GradeReview.model_validate(asdict(alert)),
        criterion_reviews=criterion_reviews,
        model_version=(
            model_result.reported_model_version or model_result.requested_model
        ),
        requested_model=model_result.requested_model,
        reported_model_version=model_result.reported_model_version,
        prompt_version=model_result.prompt_version,
        prompt_hash=model_result.prompt_hash,
        ai_latency_ms=model_result.ai_latency_ms,
    )