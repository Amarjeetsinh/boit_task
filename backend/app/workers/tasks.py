"""Celery tasks executing guarded read-only MySQL analytics."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseExecutionError
from app.guardrails import GuardrailViolationError
from app.schemas.analytics import GuardrailReport, QuestionRequest
from app.services.analyst_service import get_analyst_service
from app.services.nl_to_sql import InvalidQuestionError
from app.workers.celery_app import celery_app


@celery_app.task(
    name="conversational_analyst.run_analytics_query",
    bind=True,
    acks_late=True,
    max_retries=1,
    default_retry_delay=1,
)
def run_analytics_query_task(
    self: Any,
    payload_dict: dict[str, Any],
) -> dict[str, Any]:
    """Execute NL guardrails, NL-to-SQL, SQL guardrails, and read-only MySQL query inside Celery worker."""
    service = get_analyst_service()
    request = QuestionRequest.model_validate(payload_dict)

    try:
        response = service.ask_question(request)
        return {
            "status": "completed",
            "result": response.model_dump(mode="json"),
            "error": None,
        }
    except InvalidQuestionError as exc:
        return {
            "status": "invalid_question",
            "result": None,
            "error": {
                "error": "InvalidQuestion",
                "message": exc.message,
                "suggestions": exc.suggestions,
            },
        }
    except GuardrailViolationError as exc:
        report = GuardrailReport(
            allowed=False,
            read_only_enforced=True,
            tables_accessed=[],
            row_limit_applied=service.settings.db_max_rows,
            pii_masked=False,
            blocked_reason=exc.message,
            checks=exc.checks,
        )
        return {
            "status": "blocked",
            "result": None,
            "error": {
                "error": "GuardrailPolicyViolation",
                "message": exc.message,
                "guardrails": report.model_dump(mode="json"),
            },
        }
    except DatabaseExecutionError as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        return {
            "status": "failed",
            "result": None,
            "error": {
                "error": "DatabaseExecutionError",
                "message": f"Database execution unavailable: {exc}",
            },
        }
