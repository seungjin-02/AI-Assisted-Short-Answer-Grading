from datetime import datetime
from typing import Annotated, Any
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4
from core.step01_DecisionEvent import CriterionAssessment, CriterionStatus, DecisionType

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]

class GradeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question
    reference_answer: Answer
    student_answer: Answer
    required_conditions: list[Question] = Field(min_length=1)

class GradeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID4
    input: GradeInput

class GradePrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_type: DecisionType
    confidence: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    reason: Reason

class ModelCriterionAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion_id: str
    status: CriterionStatus
    quote: str | None

class GradeModelOutput(GradePrediction):
    assessments: list[ModelCriterionAssessment] = Field(min_length=1)

class SignalResponse(BaseModel):
    rule_id: str
    category: str
    score: int
    reason: str
    evidence: dict[str, Any]
    is_critical_override: bool
    metadata: dict[str, Any]

class GradeReview(BaseModel):
    rubric_decision: DecisionType | None
    level: str
    risk_score: int
    uncertainty_score: int
    human_required: bool
    reason_summary: str
    signals: list[SignalResponse]

class CriterionReview(CriterionAssessment):
    criterion_text: Question
    quote: str | None = None

class GradeRecord(BaseModel):
    request_id: str
    event_id: str
    created_at: datetime

    prediction: GradePrediction
    review: GradeReview
    criterion_reviews: list[CriterionReview] | None = None

    model_version: str
    requested_model: str | None = None
    reported_model_version: str | None = None
    prompt_version: str
    prompt_hash: str
    ai_latency_ms: int

class GradeResponse(GradeRecord):
    latency_ms: int

class ErrorDetail(BaseModel):
    error_type: str
    message: str

class ErrorResponse(BaseModel):
    request_id: str
    error: ErrorDetail