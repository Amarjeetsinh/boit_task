"""Tests for multi-threaded execution, async job queuing, and idempotency handling."""

from concurrent.futures import ThreadPoolExecutor
import time
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.db.connection import DatabaseExecutionError, QueryExecutionResult
from app.main import app
from app.services.analyst_service import AnalystService, get_analyst_service
from app.services.concurrency import ThreadPoolManager
from app.services.idempotency import InMemoryIdempotencyStore


class CountingMockExecutor:
    """Thread-safe mock DB executor counting executions and simulating latency/failures."""

    def __init__(self, delay_s: float = 0.0, fail_first_n: int = 0) -> None:
        self.delay_s = delay_s
        self.fail_first_n = fail_first_n
        self.call_count = 0

    def check_health(self) -> tuple[bool, bool, str | None]:
        return True, True, None

    def get_table_row_counts(self) -> dict[str, int | None]:
        return {"branch": 8, "customer_information": 64, "transaction": 76}

    def execute_read_only(self, sql: str, max_rows: int | None = None) -> QueryExecutionResult:
        self.call_count += 1
        if self.delay_s > 0:
            time.sleep(self.delay_s)
        if self.call_count <= self.fail_first_n:
            raise DatabaseExecutionError("Simulated transient MySQL timeout")

        rows: list[dict[str, Any]] = [
            {
                "branch_code": "BR-MIA-05",
                "branch_name": "Miami Brickell",
                "city": "Miami",
                "region": "Southeast",
                "total_applications": 10,
                "rejected_applications": 8,
                "approved_applications": 2,
                "rejection_rate_pct": 80.0,
            }
        ]
        return QueryExecutionResult(
            columns=list(rows[0].keys()),
            rows=rows,
            row_count=len(rows),
            truncated=False,
            execution_time_ms=1.5,
        )


def _build_client(executor: CountingMockExecutor) -> TestClient:
    service = AnalystService(
        settings=Settings(execution_mode="threaded", worker_threads=8),
        executor=executor,  # type: ignore[arg-type]
        idempotency_store=InMemoryIdempotencyStore(ttl_seconds=300),
        thread_pool=ThreadPoolManager(max_workers=8),
    )
    app.dependency_overrides[get_analyst_service] = lambda: service
    return TestClient(app)


def test_idempotent_replay_executes_db_once() -> None:
    executor = CountingMockExecutor()
    client = _build_client(executor)
    headers = {"Idempotency-Key": "idem-replay-001"}
    payload = {"question": "Which branches have the highest rejection rate?"}

    first = client.post("/api/ask", json=payload, headers=headers)
    assert first.status_code == 200
    assert first.headers["X-Idempotency-Status"] == "fresh"
    assert executor.call_count == 1

    second = client.post("/api/ask", json=payload, headers=headers)
    assert second.status_code == 200
    assert second.headers["X-Idempotency-Status"] == "replayed"
    assert second.json()["answer"] == first.json()["answer"]
    assert executor.call_count == 1


def test_idempotency_key_conflict_on_different_payload_returns_409() -> None:
    executor = CountingMockExecutor()
    client = _build_client(executor)
    headers = {"Idempotency-Key": "idem-conflict-002"}

    first = client.post(
        "/api/ask",
        json={"question": "Which branches have the highest rejection rate?"},
        headers=headers,
    )
    assert first.status_code == 200

    conflict = client.post(
        "/api/ask",
        json={"question": "Compare retail and SME onboarding volumes."},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["error"] == "IdempotencyConflict"


def test_concurrent_duplicate_requests_coalesce_to_single_execution() -> None:
    executor = CountingMockExecutor(delay_s=0.12)
    service = AnalystService(
        settings=Settings(execution_mode="threaded", worker_threads=8),
        executor=executor,  # type: ignore[arg-type]
        idempotency_store=InMemoryIdempotencyStore(ttl_seconds=300),
        thread_pool=ThreadPoolManager(max_workers=8),
    )

    from app.schemas.analytics import QuestionRequest

    req = QuestionRequest(question="Which branches have the highest rejection rate?")

    def _call() -> str:
        outcome = service.ask_question_idempotent(req, idempotency_key="idem-concurrent-003")
        assert outcome.response is not None
        return outcome.idempotency_status

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda _: _call(), range(8)))

    assert executor.call_count == 1
    assert statuses.count("fresh") == 1
    assert all(s in {"fresh", "coalesced", "replayed"} for s in statuses)


def test_transient_db_error_releases_idempotency_key_for_retry() -> None:
    executor = CountingMockExecutor(fail_first_n=1)
    client = _build_client(executor)
    headers = {"Idempotency-Key": "idem-retry-004"}
    payload = {"question": "Which branches have the highest rejection rate?"}

    first = client.post("/api/ask", json=payload, headers=headers)
    assert first.status_code == 503
    assert executor.call_count == 1

    # Retrying with the exact same Idempotency-Key succeeds once DB recovers
    retry = client.post("/api/ask", json=payload, headers=headers)
    assert retry.status_code == 200
    assert retry.headers["X-Idempotency-Status"] == "fresh"
    assert executor.call_count == 2


def test_async_job_queue_and_polling_with_idempotency() -> None:
    executor = CountingMockExecutor()
    client = _build_client(executor)
    headers = {"Idempotency-Key": "idem-async-005"}
    payload = {"question": "Which branches have the highest rejection rate?"}

    submit1 = client.post("/api/ask/async", json=payload, headers=headers)
    assert submit1.status_code == 202
    job_id = submit1.json()["job_id"]
    assert submit1.json()["idempotency_status"] == "fresh"

    # Duplicate async submission with same Idempotency-Key returns same job_id
    submit2 = client.post("/api/ask/async", json=payload, headers=headers)
    assert submit2.status_code == 202
    assert submit2.json()["job_id"] == job_id
    assert submit2.json()["idempotency_status"] == "replayed"

    # Poll until completed
    final_status = None
    for _ in range(20):
        poll = client.get(f"/api/jobs/{job_id}")
        assert poll.status_code == 200
        body = poll.json()
        if body["status"] == "completed":
            final_status = body
            break
        time.sleep(0.05)

    assert final_status is not None
    assert final_status["result"]["row_count"] == 1
    assert executor.call_count == 1
