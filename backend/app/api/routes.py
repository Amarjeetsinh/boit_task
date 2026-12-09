"""FastAPI router exposing conversational analytics, async job queue, idempotency, schema, and guardrail endpoints."""

import asyncio
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app.config import Settings, get_settings
from app.db.connection import DatabaseExecutionError, MySQLReadOnlyExecutor, get_db_executor
from app.guardrails import GuardrailViolationError
from app.schemas.analytics import (
    AnalyticsResponse,
    AuditEntry,
    GuardrailErrorResponse,
    GuardrailReport,
    GuardrailTestRequest,
    GuardrailTestResponse,
    HealthResponse,
    IdempotencyConflictResponse,
    JobStatusResponse,
    JobSubmissionResponse,
    QuestionRequest,
    SchemaOverviewResponse,
    SuggestedQuestion,
)
from app.services.analyst_service import AnalystService, get_analyst_service
from app.services.concurrency import ThreadPoolManager, get_thread_pool
from app.services.idempotency import IdempotencyConflictError, IdempotencyInFlightError
from app.services.nl_to_sql import InvalidQuestionError

router = APIRouter(prefix="/api", tags=["Conversational Analyst"])

ModelT = TypeVar("ModelT", bound=BaseModel)


async def _parse_json_model(http_request: Request, model_cls: type[ModelT]) -> ModelT:
    """Read raw request body and validate strictly with Pydantic v2 (immune to header/embed quirks)."""
    raw_body = await http_request.body()
    if not raw_body or not raw_body.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "ValidationError",
                "message": "Request body is empty; expected a JSON object.",
                "detail": [{"type": "missing", "loc": ["body"], "msg": "Field required", "input": None}],
            },
        )
    try:
        return model_cls.model_validate_json(raw_body)
    except ValidationError as exc:
        errors = jsonable_encoder(exc.errors())
        first_err = errors[0] if errors else {}
        loc = " -> ".join(str(part) for part in first_err.get("loc", []))
        msg = first_err.get("msg", "Invalid JSON payload.")
        summary = f"Validation error at {loc}: {msg}" if loc else msg
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "ValidationError",
                "message": summary,
                "detail": errors,
            },
        ) from exc


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_settings),
    executor: MySQLReadOnlyExecutor = Depends(get_db_executor),
) -> HealthResponse:
    """Verify API, MySQL read-only readiness, and concurrency configuration."""
    connected, read_only, detail = executor.check_health()
    return HealthResponse(
        status="ok" if connected else "degraded",
        database_connected=connected,
        read_only_mode=read_only,
        database_name=settings.mysql_database,
        llm_provider=settings.llm_provider,
        execution_mode=settings.execution_mode,
        worker_threads=settings.worker_threads,
        detail=detail,
    )


@router.get("/schema", response_model=SchemaOverviewResponse)
async def get_schema(
    service: AnalystService = Depends(get_analyst_service),
    pool: ThreadPoolManager = Depends(get_thread_pool),
) -> SchemaOverviewResponse:
    """Return allowed tables, columns, foreign keys, and guardrail policies."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(pool.executor, service.get_schema_overview)


@router.get("/suggestions", response_model=list[SuggestedQuestion])
def get_suggestions(
    service: AnalystService = Depends(get_analyst_service),
) -> list[SuggestedQuestion]:
    """Return curated natural-language business questions."""
    return service.get_suggested_questions()


@router.post(
    "/ask",
    response_model=AnalyticsResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": QuestionRequest.model_json_schema()}},
        }
    },
    responses={
        400: {"description": "Question is outside the supported banking domain"},
        403: {"model": GuardrailErrorResponse, "description": "Blocked by database guardrails"},
        409: {"model": IdempotencyConflictResponse, "description": "Idempotency-Key conflict or in-flight"},
        503: {"description": "Database connection or execution error"},
    },
)
async def ask_question(
    http_request: Request,
    service: AnalystService = Depends(get_analyst_service),
    settings: Settings = Depends(get_settings),
    pool: ThreadPoolManager = Depends(get_thread_pool),
) -> JSONResponse:
    """Answer a natural-language question using thread-pooled / Celery execution and idempotency."""
    payload = await _parse_json_model(http_request, QuestionRequest)
    idempotency_key = http_request.headers.get("Idempotency-Key")

    loop = asyncio.get_running_loop()
    try:
        outcome = await loop.run_in_executor(
            pool.executor,
            service.ask_question_idempotent,
            payload,
            idempotency_key,
        )
    except IdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=IdempotencyConflictResponse(
                message=exc.message,
                idempotency_key=exc.idempotency_key,
            ).model_dump(),
        ) from exc
    except IdempotencyInFlightError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            headers={"Retry-After": "1"},
            detail=IdempotencyConflictResponse(
                message=exc.message,
                idempotency_key=exc.idempotency_key,
            ).model_dump(),
        ) from exc
    except InvalidQuestionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "InvalidQuestion",
                "message": exc.message,
                "suggestions": exc.suggestions,
            },
        ) from exc
    except GuardrailViolationError as exc:
        report = GuardrailReport(
            allowed=False,
            read_only_enforced=True,
            tables_accessed=[],
            row_limit_applied=settings.db_max_rows,
            pii_masked=False,
            blocked_reason=exc.message,
            checks=exc.checks,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=GuardrailErrorResponse(
                message=exc.message,
                guardrails=report,
            ).model_dump(),
        ) from exc
    except DatabaseExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database execution unavailable: {exc}",
        ) from exc

    if outcome.cached_error is not None:
        raise HTTPException(
            status_code=outcome.cached_error.status_code,
            headers={
                "X-Idempotency-Status": outcome.idempotency_status,
                **({"X-Idempotency-Key": idempotency_key} if idempotency_key else {}),
            },
            detail=outcome.cached_error.body,
        )

    assert outcome.response is not None
    resp_headers = {"X-Idempotency-Status": outcome.idempotency_status}
    if idempotency_key:
        resp_headers["X-Idempotency-Key"] = idempotency_key
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content=outcome.response.model_dump(mode="json"),
        headers=resp_headers,
    )


@router.post(
    "/ask/async",
    response_model=JobSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": QuestionRequest.model_json_schema()}},
        }
    },
    responses={
        409: {"model": IdempotencyConflictResponse, "description": "Idempotency-Key conflict"},
    },
)
async def ask_question_async(
    http_request: Request,
    service: AnalystService = Depends(get_analyst_service),
    pool: ThreadPoolManager = Depends(get_thread_pool),
) -> JSONResponse:
    """Enqueue an analytics question onto Celery or the multi-threaded worker pool."""
    payload = await _parse_json_model(http_request, QuestionRequest)
    idempotency_key = http_request.headers.get("Idempotency-Key")

    loop = asyncio.get_running_loop()
    try:
        submission = await loop.run_in_executor(
            pool.executor,
            service.submit_async_job,
            payload,
            idempotency_key,
        )
    except IdempotencyConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=IdempotencyConflictResponse(
                message=exc.message,
                idempotency_key=exc.idempotency_key,
            ).model_dump(),
        ) from exc
    except IdempotencyInFlightError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            headers={"Retry-After": "1"},
            detail=IdempotencyConflictResponse(
                message=exc.message,
                idempotency_key=exc.idempotency_key,
            ).model_dump(),
        ) from exc

    resp_headers = {"X-Idempotency-Status": submission.idempotency_status}
    if idempotency_key:
        resp_headers["X-Idempotency-Key"] = idempotency_key
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content=submission.model_dump(mode="json"),
        headers=resp_headers,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(
    job_id: str,
    service: AnalystService = Depends(get_analyst_service),
) -> JobStatusResponse:
    """Poll status and result of a queued Celery or threaded analytics job."""
    job = service.get_job_status(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' was not found.",
        )
    return job


@router.post(
    "/guardrails/check",
    response_model=GuardrailTestResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": GuardrailTestRequest.model_json_schema()}},
        }
    },
)
async def check_guardrails(
    http_request: Request,
    service: AnalystService = Depends(get_analyst_service),
) -> GuardrailTestResponse:
    """Dry-run NL and SQL guardrails without executing against MySQL."""
    payload = await _parse_json_model(http_request, GuardrailTestRequest)
    if payload.question is None and payload.sql_query is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide either 'question' or 'sql_query' to test guardrails.",
        )
    return service.test_guardrails(payload)


@router.get("/audit", response_model=list[AuditEntry])
def get_audit_log(
    service: AnalystService = Depends(get_analyst_service),
) -> list[AuditEntry]:
    """Return recent query and guardrail evaluation audit entries."""
    return service.get_recent_audits()
