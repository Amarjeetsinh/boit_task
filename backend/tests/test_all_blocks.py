"""Comprehensive sample test dataset covering every architectural block end-to-end."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.connection import DatabaseExecutionError, QueryExecutionResult
from app.guardrails import GuardrailViolationError, validate_and_sanitize_sql, validate_nl_question
from app.main import app
from app.schemas.analytics import QuestionRequest
from app.services.analyst_service import AnalystService, get_analyst_service
from app.services.answer_synthesizer import synthesize_answer
from app.services.concurrency import ThreadPoolManager
from app.services.idempotency import InMemoryIdempotencyStore
from app.services.nl_to_sql import generate_sql_plan


SAMPLE_ROWS_BY_INTENT: dict[str, list[dict[str, Any]]] = {
    "monthly_onboarding_by_segment": [
        {"month": "2026-06", "customer_segment": "Retail", "application_count": 3, "approved_count": 2, "rejected_count": 1},
        {"month": "2026-06", "customer_segment": "SME", "application_count": 4, "approved_count": 2, "rejected_count": 2},
        {"month": "2026-07", "customer_segment": "Corporate", "application_count": 1, "approved_count": 1, "rejected_count": 0},
        {"month": "2026-07", "customer_segment": "Retail", "application_count": 4, "approved_count": 4, "rejected_count": 0},
    ],
    "branch_rejection_rate": [
        {"branch_code": "BR-MIA-05", "branch_name": "Miami Brickell", "city": "Miami", "region": "Southeast", "total_applications": 10, "rejected_applications": 8, "approved_applications": 2, "rejection_rate_pct": 80.0},
        {"branch_code": "BR-CHI-03", "branch_name": "Chicago Loop", "city": "Chicago", "region": "Midwest", "total_applications": 9, "rejected_applications": 4, "approved_applications": 4, "rejection_rate_pct": 44.44},
        {"branch_code": "BR-NYC-01", "branch_name": "Manhattan Downtown", "city": "New York", "region": "Northeast", "total_applications": 10, "rejected_applications": 0, "approved_applications": 10, "rejection_rate_pct": 0.0},
    ],
    "branch_approval_rate": [
        {"branch_code": "BR-NYC-01", "branch_name": "Manhattan Downtown", "city": "New York", "region": "Northeast", "total_applications": 10, "approved_applications": 10, "rejected_applications": 0, "approval_rate_pct": 100.0},
        {"branch_code": "BR-MIA-05", "branch_name": "Miami Brickell", "city": "Miami", "region": "Southeast", "total_applications": 10, "approved_applications": 2, "rejected_applications": 8, "approval_rate_pct": 20.0},
    ],
    "compare_retail_sme_onboarding": [
        {"customer_segment": "SME", "total_applications": 32, "approved_volume": 16, "rejected_volume": 13, "in_progress_volume": 3, "approval_rate_pct": 50.0},
        {"customer_segment": "Retail", "total_applications": 25, "approved_volume": 20, "rejected_volume": 4, "in_progress_volume": 1, "approval_rate_pct": 80.0},
    ],
    "top_customers_by_transaction_value": [
        {"customer_code": "CUST-1018", "customer_name": "Vanguard Semiconductor Corp", "customer_segment": "Corporate", "branch_name": "San Francisco Market St", "transaction_count": 4, "total_transaction_value": 3450000.0, "avg_transaction_value": 862500.0},
        {"customer_code": "CUST-1009", "customer_name": "Aurelia Capital Partners", "customer_segment": "Corporate", "branch_name": "Manhattan Downtown", "transaction_count": 4, "total_transaction_value": 2820000.0, "avg_transaction_value": 705000.0},
    ],
    "transactions_by_channel": [
        {"channel": "Web", "transaction_count": 45, "total_value": 12450000.0, "avg_value": 276666.67},
        {"channel": "Branch", "transaction_count": 18, "total_value": 4210000.0, "avg_value": 233888.89},
        {"channel": "Mobile", "transaction_count": 21, "total_value": 412000.0, "avg_value": 19619.05},
    ],
    "transactions_by_type": [
        {"transaction_type": "Deposit", "transaction_count": 32, "total_value": 8450000.0, "avg_value": 264062.5},
        {"transaction_type": "Transfer", "transaction_count": 18, "total_value": 4120000.0, "avg_value": 228888.89},
    ],
    "transactions_by_branch": [
        {"branch_code": "BR-SFO-02", "branch_name": "San Francisco Market St", "region": "West", "transaction_count": 20, "total_transaction_value": 7450000.0},
        {"branch_code": "BR-NYC-01", "branch_name": "Manhattan Downtown", "region": "Northeast", "transaction_count": 22, "total_transaction_value": 6520000.0},
    ],
    "transactions_by_segment": [
        {"customer_segment": "Corporate", "active_customers": 7, "transaction_count": 22, "total_transaction_value": 14360000.0, "avg_transaction_value": 652727.27},
        {"customer_segment": "SME", "active_customers": 15, "transaction_count": 33, "total_transaction_value": 4380000.0, "avg_transaction_value": 132727.27},
    ],
    "monthly_transactions": [
        {"month": "2026-08", "transaction_count": 10, "total_transaction_value": 2980000.0, "avg_transaction_value": 298000.0},
        {"month": "2026-09", "transaction_count": 14, "total_transaction_value": 3420000.0, "avg_transaction_value": 244285.71},
    ],
    "customer_risk_distribution": [
        {"risk_rating": "High", "customer_segment": "SME", "customer_count": 9, "rejected_count": 9, "avg_monthly_income_usd": 52000.0},
        {"risk_rating": "Low", "customer_segment": "Retail", "customer_count": 20, "rejected_count": 0, "avg_monthly_income_usd": 11500.0},
    ],
    "onboarding_by_channel": [
        {"onboarding_channel": "Digital", "application_count": 26, "approved_count": 19, "avg_processing_days": 3.4},
        {"onboarding_channel": "Branch", "application_count": 17, "approved_count": 11, "avg_processing_days": 4.5},
    ],
    "onboarding_processing_summary": [
        {"kyc_stage": "Completed", "application_count": 43, "avg_processing_days": 4.1},
        {"kyc_stage": "Submitted", "application_count": 2, "avg_processing_days": 7.5},
    ],
    "customer_onboarding_list": [
        {"application_code": "ONB-0064", "customer_name": "Capitol Hill Ventures", "customer_segment": "SME", "branch_name": "Austin Tech Hub", "onboarding_channel": "Digital", "onboarding_status": "Approved", "kyc_stage": "Completed", "application_date": "2026-12-08", "processing_days": 1},
    ],
    "onboarding_status_summary": [
        {"onboarding_status": "Approved", "application_count": 43, "avg_processing_days": 4.1, "share_pct": 67.19},
        {"onboarding_status": "Rejected", "application_count": 16, "avg_processing_days": 3.8, "share_pct": 25.00},
    ],
    "rejection_reasons": [
        {"rejection_reason": "Incomplete Beneficial Owner", "rejected_count": 4, "share_pct": 25.0},
        {"rejection_reason": "Identity Verification Failed", "rejected_count": 2, "share_pct": 12.5},
    ],
    "branch_overview": [
        {"branch_code": "BR-SFO-02", "branch_name": "San Francisco Market St", "city": "San Francisco", "region": "West", "manager_name": "Marcus Vance", "customer_applications": 9, "completed_tx_value": 7450000.0},
    ],
    "transaction_summary_by_status": [
        {"status": "Completed", "transaction_count": 86, "total_value": 18850000.0, "avg_value": 219186.05},
        {"status": "Pending", "transaction_count": 2, "total_value": 254200.0, "avg_value": 127100.0},
    ],
    "segment_overview": [
        {"customer_segment": "SME", "total_customers": 32, "approved_customers": 16, "rejected_customers": 13, "avg_monthly_income_usd": 84000.0},
        {"customer_segment": "Retail", "total_customers": 25, "approved_customers": 20, "rejected_customers": 4, "avg_monthly_income_usd": 10500.0},
    ],
}


ALL_BLOCK_PROMPTS: list[tuple[str, str]] = [
    ("Show monthly onboarding applications by customer segment.", "monthly_onboarding_by_segment"),
    ("Which branches have the highest rejection rate?", "branch_rejection_rate"),
    ("Which branches have the highest approval rate?", "branch_approval_rate"),
    ("Compare retail and SME onboarding volumes.", "compare_retail_sme_onboarding"),
    ("Show the top five customers by transaction value.", "top_customers_by_transaction_value"),
    ("Show transaction volume by channel.", "transactions_by_channel"),
    ("Show transaction volume by transaction type.", "transactions_by_type"),
    ("Show transaction value by branch.", "transactions_by_branch"),
    ("Show transaction value by customer segment.", "transactions_by_segment"),
    ("Show monthly transaction trends.", "monthly_transactions"),
    ("Show customer risk rating distribution.", "customer_risk_distribution"),
    ("Show onboarding applications by channel.", "onboarding_by_channel"),
    ("Show onboarding processing days by stage.", "onboarding_processing_summary"),
    ("List recent customer onboarding applications.", "customer_onboarding_list"),
    ("Show customer onboarding status summary.", "onboarding_status_summary"),
    ("What are the most common rejection reasons?", "rejection_reasons"),
    ("Show branch overview.", "branch_overview"),
    ("Show transaction summary.", "transaction_summary_by_status"),
    ("Show customer segment overview.", "segment_overview"),
]


class SampleBlockExecutor:
    """Mock executor serving realistic sample rows for every intent block."""

    def __init__(self, fail_db: bool = False) -> None:
        self.fail_db = fail_db

    def check_health(self) -> tuple[bool, bool, str | None]:
        return (not self.fail_db), (not self.fail_db), ("Simulated DB down" if self.fail_db else None)

    def get_table_row_counts(self) -> dict[str, int | None]:
        return {"branch": 8, "customer_information": 64, "customer_onboarding": 64, "transaction": 90}

    def execute_read_only(self, sql: str, max_rows: int | None = None) -> QueryExecutionResult:
        if self.fail_db:
            raise DatabaseExecutionError("Simulated MySQL unavailable")

        lower = sql.lower()
        if "rejection_reason" in lower and "where onboarding_status = 'rejected'" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["rejection_reasons"]
        elif "approval_rate_pct" in lower and "customer_onboarding" in lower and "branch b" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["branch_approval_rate"]
        elif "rejection_rate_pct" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["branch_rejection_rate"]
        elif "customer_segment in ('retail', 'sme')" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["compare_retail_sme_onboarding"]
        elif "date_format(application_date" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["monthly_onboarding_by_segment"]
        elif "total_transaction_value" in lower and "customer_name" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["top_customers_by_transaction_value"]
        elif "group by channel" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["transactions_by_channel"]
        elif "group by transaction_type" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["transactions_by_type"]
        elif "completed_tx_value" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["branch_overview"]
        elif "from branch b" in lower and "transaction" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["transactions_by_branch"]
        elif "group by c.customer_segment" in lower and "transaction" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["transactions_by_segment"]
        elif "date_format(transaction_date" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["monthly_transactions"]
        elif "risk_rating" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["customer_risk_distribution"]
        elif "group by onboarding_channel" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["onboarding_by_channel"]
        elif "group by kyc_stage" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["onboarding_processing_summary"]
        elif "o.application_code" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["customer_onboarding_list"]
        elif "group by onboarding_status" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["onboarding_status_summary"]
        elif "group by status" in lower:
            rows = SAMPLE_ROWS_BY_INTENT["transaction_summary_by_status"]
        else:
            rows = SAMPLE_ROWS_BY_INTENT["segment_overview"]

        cols = list(rows[0].keys())
        return QueryExecutionResult(
            columns=cols,
            rows=rows,
            row_count=len(rows),
            truncated=False,
            execution_time_ms=1.1,
        )


@pytest.mark.parametrize("question,expected_intent", ALL_BLOCK_PROMPTS)
def test_every_nl_to_sql_guardrail_and_synthesizer_block(question: str, expected_intent: str) -> None:
    nl_checks = validate_nl_question(question)
    assert all(c.passed for c in nl_checks)

    plan = generate_sql_plan(question)
    assert plan.intent == expected_intent

    sanitized = validate_and_sanitize_sql(plan.sql, max_rows=100)
    assert sanitized.sql.upper().startswith(("SELECT", "WITH"))
    assert "LIMIT" in sanitized.sql.upper()

    rows = SAMPLE_ROWS_BY_INTENT[expected_intent]
    synth = synthesize_answer(question, expected_intent, list(rows[0].keys()), rows)
    assert synth.answer
    assert len(synth.kpis) >= 1
    assert synth.chart is not None
    assert synth.chart.chart_type in {"bar", "grouped_bar", "line"}


def test_synthesizer_empty_rows_block() -> None:
    synth = synthesize_answer("Show monthly onboarding", "monthly_onboarding_by_segment", ["month"], [])
    assert "No matching records" in synth.answer
    assert synth.kpis[0].value == "0"
    assert synth.chart is None


def test_all_api_blocks() -> None:
    service = AnalystService(
        settings=Settings(execution_mode="threaded", worker_threads=4),
        executor=SampleBlockExecutor(),  # type: ignore[arg-type]
        idempotency_store=InMemoryIdempotencyStore(ttl_seconds=120),
        thread_pool=ThreadPoolManager(max_workers=4),
    )
    app.dependency_overrides[get_analyst_service] = lambda: service
    client = TestClient(app)

    # 1. All 19 analytical prompts via /api/ask
    for idx, (question, expected_intent) in enumerate(ALL_BLOCK_PROMPTS):
        resp = client.post(
            "/api/ask",
            json={"question": question},
            headers={"Idempotency-Key": f"block-test-{idx}"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["intent"] == expected_intent
        assert len(body["kpis"]) >= 1
        assert body["chart"] is not None
        assert body["guardrails"]["allowed"] is True

    # 2. 404 Job not found block
    not_found = client.get("/api/jobs/non-existent-job-id")
    assert not_found.status_code == 404
    app.dependency_overrides.clear()


def test_celery_task_block(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("celery")
    from app.workers.tasks import run_analytics_query_task

    service = AnalystService(
        settings=Settings(execution_mode="threaded", worker_threads=4),
        executor=SampleBlockExecutor(),  # type: ignore[arg-type]
        idempotency_store=InMemoryIdempotencyStore(ttl_seconds=120),
        thread_pool=ThreadPoolManager(max_workers=4),
    )
    monkeypatch.setattr("app.workers.tasks.get_analyst_service", lambda: service)

    task_out = run_analytics_query_task.apply(
        args=[QuestionRequest(question="Show customer onboarding").model_dump(mode="json")]
    ).get()
    assert task_out["status"] == "completed"
    assert task_out["result"]["row_count"] > 0


def test_503_database_unavailable_error_block() -> None:
    service = AnalystService(
        settings=Settings(execution_mode="threaded", worker_threads=2),
        executor=SampleBlockExecutor(fail_db=True),  # type: ignore[arg-type]
        idempotency_store=InMemoryIdempotencyStore(ttl_seconds=120),
        thread_pool=ThreadPoolManager(max_workers=2),
    )
    app.dependency_overrides[get_analyst_service] = lambda: service
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert health.json()["database_connected"] is False

    resp = client.post("/api/ask", json={"question": "Show customer onboarding"})
    assert resp.status_code == 503
    app.dependency_overrides.clear()
