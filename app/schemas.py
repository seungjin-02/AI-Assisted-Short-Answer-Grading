from datetime import datetime
from typing import Annotated, Any, Literal, Self
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4, AwareDatetime, model_validator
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

class GradeSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=5, ge=1, le=100)
    sort_order: Literal["asc", "desc"] = "desc"
    rubric: Literal["approve", "reject", "hold"] | None = None
    level: Literal["INFO", "WARN", "CRITICAL"] | None = None
    human: bool | None = None

    created_from: AwareDatetime | None = None
    created_to: AwareDatetime | None = None
    cursor_created_at: AwareDatetime | None = None
    cursor_request_id: UUID4 | None = None

    @model_validator(mode="after")
    def validate_search(self) -> Self:
        if self.created_from is not None and self.created_to is not None and self.created_from >= self.created_to:
            raise ValueError("created_from must be earlier than created_to")

        if (self.cursor_created_at is None) != (self.cursor_request_id is None):
            raise ValueError("Both cursor fields must be provided together")

        return self


class GradeCursor(BaseModel):
    created_at: AwareDatetime
    request_id: UUID4

class GradeListResponse(BaseModel):
    alerts: list[GradeRecord]
    count: int
    limit: int
    next_cursor: GradeCursor | None

class ErrorDetail(BaseModel):
    error_type: str
    message: str

class ErrorResponse(BaseModel):
    request_id: str
    error: ErrorDetail