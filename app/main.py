from pathlib import Path
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import UUID4

from app.grade_repository import DuplicateGradeError, get_grade, save_grade, search_grades
from app.schemas import ErrorDetail, ErrorResponse, GradeListResponse, GradeRecord, GradeRequest, GradeResponse, GradeSearch
from app.services.evaluation_service import evaluate_grade
from app.services.grading_service import GradeAIError, request_prediction
from app.utils.structured_logging import log_request_completed

app = FastAPI(title="AI Short-Answer Grading Review")

review_dir = Path(__file__).resolve().parent / "review"
app.mount("/review-assets", StaticFiles(directory=review_dir), name="review-assets") # CSS와 JavaScript를 받을 주소 열기

@app.get("/review", response_class=HTMLResponse, include_in_schema=False)
def review_page() -> FileResponse: # 8080/review 대시보드 열기
    return FileResponse(review_dir / "index.html", media_type="text/html")

def error_response(request: Request, status_code: int, error_type: str, message: str) -> JSONResponse:
    request.state.error_type = error_type

    body = ErrorResponse(
        request_id=request.state.request_id,
        error=ErrorDetail(error_type=error_type, message=message),
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
    )

@app.middleware("http")
async def request_middleware(request: Request, call_next):
    request.state.request_id = str(uuid4())
    request.state.started_at = perf_counter()
    request.state.stage = "routing"
    request.state.model_version = None
    request.state.ai_latency_ms = None
    request.state.error_type = None
    request.state.persistence_outcome = "not_attempted"

    try:
        response = await call_next(request)
    except Exception:
        if request.state.stage == "persistence":
            request.state.persistence_outcome = "failed"
            response = error_response(
                request,500,"persistence_error","Could not save grading result"
            )
        else:
            response = error_response(
                request,500,"internal_error","Could not complete the request",
            )

    latency_ms = round((perf_counter() - request.state.started_at) * 1000)

    log_request_completed(
        request_id=request.state.request_id,
        status_code=response.status_code,
        latency_ms=latency_ms,
        model_version=request.state.model_version,
        ai_latency_ms=request.state.ai_latency_ms,
        error_type=request.state.error_type,
        failure_stage=request.state.stage if response.status_code >= 400 else None,
        persistence_outcome=request.state.persistence_outcome,
    )

    return response

@app.exception_handler(RequestValidationError)
async def except_request(request: Request, _exc: RequestValidationError) -> JSONResponse:
    request.state.stage = "request_validation"

    return error_response(
        request,
        422,
        "request_validation_error",
        "Invalid grading request.",
    )

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

@app.post("/grade", status_code=201, response_model=GradeResponse)
def grade(payload: GradeRequest, request: Request):
    request_id = str(payload.request_id)
    request.state.request_id = request_id
    request.state.stage = "ai_call"

    try:
        model_result = request_prediction(payload.input)
    except GradeAIError as exc:
        request.state.stage = exc.failure_stage

        return error_response(
            request, exc.status_code, exc.error_type, str(exc)
        )

    request.state.model_version = model_result.reported_model_version or model_result.requested_model
    request.state.ai_latency_ms = model_result.ai_latency_ms
    request.state.stage = "core_evaluation"
    record = evaluate_grade(request_id, payload.input, model_result)

    request.state.stage = "persistence"
    try:
        save_grade(record)
    except DuplicateGradeError:
        request.state.persistence_outcome = "duplicate"
        return error_response(
            request,409,"duplicate_grade","A grading record already exists for this request ID"
        )

    request.state.persistence_outcome = "saved"
    request.state.stage = "response_preparation"
    latency_ms = round((perf_counter() - request.state.started_at) * 1000)

    return GradeResponse(**record.model_dump(), latency_ms=latency_ms)

@app.get("/grades", response_model=GradeListResponse)
def list_grades(query: Annotated[GradeSearch, Query()], request: Request) -> GradeListResponse:
    request.state.stage = "lookup"
    return search_grades(query)

@app.get("/grades/{request_id}", response_model=GradeRecord)
def read_grade(request_id: UUID4, request: Request):
    request_id_text = str(request_id)
    request.state.request_id = request_id_text
    request.state.stage = "lookup"

    record = get_grade(request_id_text)
    if record is None:
        return error_response(
            request,404,"grade_not_found","Grading record was not found",
        )

    return record