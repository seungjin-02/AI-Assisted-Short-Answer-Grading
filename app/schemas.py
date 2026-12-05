from datetime import datetime
from typing import Annotated, Any
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4
from core.step01_DecisionEvent import CriterionAssessment, CriterionStatus, DecisionType

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]

# 채점자가 POST /grade로 보내는 입력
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

# API에서 사용자에게 보여주는 Gemini의 채점 제안.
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

# Gemini 응답에는 전체 제안과 조건별 판정이 함께 들어온다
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

# core의 AlertOutput에서 API에 노출할 검토 결과
class GradeReview(BaseModel):
    rubric_decision: DecisionType | None
    level: str
    risk_score: int
    uncertainty_score: int
    human_required: bool
    reason_summary: str
    signals: list[SignalResponse]

# 상세 조회용으로 조건별 판정에 채점자가 입력한 조건 문구를 붙인다
class CriterionReview(CriterionAssessment):
    criterion_text: Question

# DynamoDB 저장과 GET /grades/{alert_id}에서 공통으로 사용하는 형식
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

# 이번 HTTP 요청의 전체 처리 시간은 POST 응답에 추가한다
class GradeResponse(GradeRecord):
    latency_ms: int

class ErrorDetail(BaseModel):
    error_type: str
    message: str

class ErrorResponse(BaseModel):
    request_id: str
    error: ErrorDetail