"""Orchestrates NL guardrails, NL-to-SQL planning, SQL guardrails, DB execution, and audit logging."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import threading
from typing import Any, Literal

from app.config import Settings, get_settings
from app.db.connection import DatabaseExecutionError, MySQLReadOnlyExecutor, get_db_executor
from app.guardrails import (
    ALLOWED_TABLES,
    PII_COLUMNS,
    GuardrailViolationError,
    mask_pii_rows,
    validate_and_sanitize_sql,
    validate_nl_question,
)
from app.schemas.analytics import (
    AnalyticsResponse,
    AuditEntry,
    ColumnMetadata,
    ForeignKeyMetadata,
    GuardrailCheck,
    GuardrailReport,
    GuardrailTestRequest,
    GuardrailTestResponse,
    JobStatusResponse,
    JobSubmissionResponse,
    QuestionRequest,
    SchemaOverviewResponse,
    SuggestedQuestion,
    TableMetadata,
)
from app.services.answer_synthesizer import synthesize_answer
from app.services.concurrency import ThreadPoolManager, get_thread_pool
from app.services.idempotency import (
    CachedOutcome,
    InMemoryIdempotencyStore,
    RedisIdempotencyStore,
    compute_request_fingerprint,
    get_idempotency_store,
)
from app.services.nl_to_sql import InvalidQuestionError, generate_sql_plan


class IdempotentAskOutcome:
    """Result wrapper for idempotency-aware ask execution."""

    def __init__(
        self,
        idempotency_status: Literal["fresh", "replayed", "coalesced"],
        response: AnalyticsResponse | None = None,
        cached_error: CachedOutcome | None = None,
    ) -> None:
        self.idempotency_status = idempotency_status
        self.response = response
        self.cached_error = cached_error


class AnalystService:
    """Coordinates safe conversational analytics over MySQL."""

    def __init__(
        self,
        settings: Settings | None = None,
        executor: MySQLReadOnlyExecutor | None = None,
        idempotency_store: InMemoryIdempotencyStore | RedisIdempotencyStore | None = None,
        thread_pool: ThreadPoolManager | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._executor = executor or get_db_executor()
        self._idempotency = idempotency_store or get_idempotency_store(self._settings)
        self._thread_pool = thread_pool or get_thread_pool(self._settings)
        self._audit_lock = threading.Lock()
        self._audit_log: deque[AuditEntry] = deque(maxlen=100)

    @property
    def settings(self) -> Settings:
        return self._settings

    def _record_audit(
        self,
        question: str,
        intent: str,
        allowed: bool,
        blocked_reason: str | None = None,
        row_count: int = 0,
        execution_time_ms: float = 0.0,
    ) -> None:
        entry = AuditEntry(
            timestamp=datetime.now(timezone.utc),
            question=question,
            intent=intent,
            allowed=allowed,
            blocked_reason=blocked_reason,
            row_count=row_count,
            execution_time_ms=execution_time_ms,
        )
        with self._audit_lock:
            self._audit_log.appendleft(entry)

    def get_recent_audits(self) -> list[AuditEntry]:
        """Return most recent query & guardrail audit entries."""
        with self._audit_lock:
            return list(self._audit_log)

    def ask_question(self, request: QuestionRequest) -> AnalyticsResponse:
        """Process a natural-language business question end-to-end with guardrails."""
        # 1. Natural-language input guardrail
        try:
            nl_checks = validate_nl_question(
                request.question,
                max_length=self._settings.max_question_length,
            )
        except GuardrailViolationError as exc:
            self._record_audit(
                question=request.question,
                intent="blocked_nl_guardrail",
                allowed=False,
                blocked_reason=exc.message,
            )
            report = GuardrailReport(
                allowed=False,
                read_only_enforced=True,
                tables_accessed=[],
                row_limit_applied=self._settings.db_max_rows,
                pii_masked=False,
                blocked_reason=exc.message,
                checks=exc.checks,
            )
            raise GuardrailViolationError(exc.message, report.checks) from exc

        # 2. Convert NL to candidate SQL
        plan = generate_sql_plan(
            question=request.question,
            history=request.conversation_history,
            settings=self._settings,
        )

        # 3. Validate and sanitize generated SQL through AST/token guardrails
        try:
            sanitized = validate_and_sanitize_sql(
                plan.sql,
                max_rows=self._settings.db_max_rows,
            )
        except GuardrailViolationError as exc:
            self._record_audit(
                question=request.question,
                intent=plan.intent,
                allowed=False,
                blocked_reason=exc.message,
            )
            raise GuardrailViolationError(exc.message, nl_checks + exc.checks) from exc

        # 4. Execute against read-only MySQL connection pool
        db_res = self._executor.execute_read_only(
            sanitized.sql,
            max_rows=sanitized.row_limit_applied,
        )

        # 5. Apply PII masking guardrail if sensitive columns were returned
        masked_rows, pii_masked = mask_pii_rows(
            db_res.rows,
            enabled=self._settings.mask_pii_fields,
        )

        all_checks = nl_checks + sanitized.checks + [
            GuardrailCheck(
                name="db_session_read_only",
                passed=True,
                detail=f"Executed under MySQL READ ONLY session (timeout={self._settings.db_query_timeout_ms}ms).",
            ),
            GuardrailCheck(
                name="pii_output_guard",
                passed=True,
                detail="Sensitive PII fields masked." if pii_masked else "No unmasked PII fields in result.",
            ),
        ]

        guardrail_report = GuardrailReport(
            allowed=True,
            read_only_enforced=True,
            tables_accessed=sanitized.tables_accessed,
            row_limit_applied=sanitized.row_limit_applied,
            pii_masked=pii_masked,
            blocked_reason=None,
            checks=all_checks,
        )

        # 6. Synthesize grounded narrative + chart spec
        synthesized = synthesize_answer(
            question=request.question,
            intent=plan.intent,
            columns=db_res.columns,
            rows=masked_rows,
        )

        self._record_audit(
            question=request.question,
            intent=plan.intent,
            allowed=True,
            row_count=db_res.row_count,
            execution_time_ms=db_res.execution_time_ms,
        )

        return AnalyticsResponse(
            question=request.question,
            intent=plan.intent,
            engine_used=plan.engine_used,
            answer=synthesized.answer,
            highlights=synthesized.highlights,
            kpis=synthesized.kpis,
            sql_query=sanitized.sql,
            columns=db_res.columns,
            rows=masked_rows,
            row_count=db_res.row_count,
            truncated=db_res.truncated,
            execution_time_ms=db_res.execution_time_ms,
            chart=synthesized.chart,
            follow_up_suggestions=plan.follow_ups,
            guardrails=guardrail_report,
            timestamp=datetime.now(timezone.utc),
        )

    def _execute_via_configured_backend(self, request: QuestionRequest) -> AnalyticsResponse:
        """Execute query via Celery distributed worker (with threaded fallback) or local thread."""
        if self._settings.execution_mode == "celery":
            try:
                from app.workers.tasks import run_analytics_query_task

                async_res = run_analytics_query_task.delay(request.model_dump(mode="json"))
                task_payload = async_res.get(timeout=self._settings.celery_task_wait_timeout_s)
                status_val = task_payload.get("status")
                if status_val == "completed" and task_payload.get("result"):
                    return AnalyticsResponse.model_validate(task_payload["result"])
                err = task_payload.get("error") or {}
                if status_val == "invalid_question":
                    raise InvalidQuestionError(
                        err.get("message", "Invalid question."),
                        suggestions=err.get("suggestions"),
                    )
                if status_val == "blocked":
                    checks_raw = (err.get("guardrails") or {}).get("checks") or []
                    checks = [GuardrailCheck.model_validate(c) for c in checks_raw]
                    raise GuardrailViolationError(err.get("message", "Blocked by guardrails."), checks)
                raise DatabaseExecutionError(err.get("message", "Celery worker execution error."))
            except (InvalidQuestionError, GuardrailViolationError, DatabaseExecutionError):
                raise
            except Exception:
                # If Redis/Celery broker is unavailable, degrade gracefully to multi-threaded execution
                return self.ask_question(request)

        return self.ask_question(request)

    def ask_question_idempotent(
        self,
        request: QuestionRequest,
        idempotency_key: str | None = None,
    ) -> IdempotentAskOutcome:
        """Execute /api/ask with full idempotency (replay, coalescing, conflict, transient release)."""
        clean_key = idempotency_key.strip()[:128] if idempotency_key else ""
        if not clean_key:
            response = self._execute_via_configured_backend(request)
            return IdempotentAskOutcome(idempotency_status="fresh", response=response)

        fingerprint = compute_request_fingerprint(request.question, request.conversation_history)
        acq = self._idempotency.acquire(
            key=clean_key,
            fingerprint=fingerprint,
            wait_timeout_s=self._settings.celery_task_wait_timeout_s,
        )

        if acq.role in {"replayed", "coalesced"} and acq.cached is not None:
            if acq.cached.outcome_kind == "success":
                return IdempotentAskOutcome(
                    idempotency_status=acq.role,
                    response=AnalyticsResponse.model_validate(acq.cached.body),
                )
            return IdempotentAskOutcome(
                idempotency_status=acq.role,
                cached_error=acq.cached,
            )

        try:
            response = self._execute_via_configured_backend(request)
        except InvalidQuestionError as exc:
            self._idempotency.complete(
                clean_key,
                CachedOutcome(
                    status_code=400,
                    outcome_kind="client_error",
                    body={
                        "error": "InvalidQuestion",
                        "message": exc.message,
                        "suggestions": exc.suggestions,
                    },
                ),
            )
            raise
        except GuardrailViolationError as exc:
            report = GuardrailReport(
                allowed=False,
                read_only_enforced=True,
                tables_accessed=[],
                row_limit_applied=self._settings.db_max_rows,
                pii_masked=False,
                blocked_reason=exc.message,
                checks=exc.checks,
            )
            self._idempotency.complete(
                clean_key,
                CachedOutcome(
                    status_code=403,
                    outcome_kind="client_error",
                    body={
                        "error": "GuardrailPolicyViolation",
                        "message": exc.message,
                        "guardrails": report.model_dump(mode="json"),
                    },
                ),
            )
            raise
        except Exception:
            # Release key on transient DB or technical failure so client retries succeed
            self._idempotency.release(clean_key)
            raise

        self._idempotency.complete(
            clean_key,
            CachedOutcome(
                status_code=200,
                outcome_kind="success",
                body=response.model_dump(mode="json"),
            ),
        )
        return IdempotentAskOutcome(idempotency_status="fresh", response=response)

    def submit_async_job(
        self,
        request: QuestionRequest,
        idempotency_key: str | None = None,
    ) -> JobSubmissionResponse:
        """Queue an analytics job on Celery or the multi-threaded worker pool."""
        clean_key = idempotency_key.strip() if idempotency_key else None
        if clean_key:
            fingerprint = compute_request_fingerprint(request.question, request.conversation_history)
            acq = self._idempotency.acquire(
                key=f"job:{clean_key}",
                fingerprint=fingerprint,
                wait_timeout_s=2.0,
            )
            if acq.role in {"replayed", "coalesced"} and acq.cached is not None:
                return JobSubmissionResponse.model_validate(
                    {
                        **acq.cached.body,
                        "idempotency_status": acq.role,
                    }
                )

        def _record_job_submission(sub: JobSubmissionResponse) -> JobSubmissionResponse:
            if clean_key:
                self._idempotency.complete(
                    f"job:{clean_key}",
                    CachedOutcome(
                        status_code=202,
                        outcome_kind="success",
                        body=sub.model_dump(mode="json"),
                    ),
                )
            return sub

        if self._settings.execution_mode == "celery":
            try:
                from app.workers.tasks import run_analytics_query_task

                async_res = run_analytics_query_task.delay(request.model_dump(mode="json"))
                return _record_job_submission(
                    JobSubmissionResponse(
                        job_id=async_res.id,
                        status="queued",
                        idempotency_key=clean_key,
                        idempotency_status="fresh",
                        execution_backend="celery",
                    )
                )
            except Exception:
                if clean_key:
                    self._idempotency.release(f"job:{clean_key}")
                # Fallback to in-process thread pool if broker is unavailable

        def _threaded_job_fn() -> tuple[str, dict[str, Any] | None, dict[str, Any] | None]:
            try:
                res = self.ask_question(request)
                return "completed", res.model_dump(mode="json"), None
            except InvalidQuestionError as exc:
                return "invalid_question", None, {
                    "error": "InvalidQuestion",
                    "message": exc.message,
                    "suggestions": exc.suggestions,
                }
            except GuardrailViolationError as exc:
                report = GuardrailReport(
                    allowed=False,
                    read_only_enforced=True,
                    tables_accessed=[],
                    row_limit_applied=self._settings.db_max_rows,
                    pii_masked=False,
                    blocked_reason=exc.message,
                    checks=exc.checks,
                )
                return "blocked", None, {
                    "error": "GuardrailPolicyViolation",
                    "message": exc.message,
                    "guardrails": report.model_dump(mode="json"),
                }
            except DatabaseExecutionError as exc:
                return "failed", None, {
                    "error": "DatabaseExecutionError",
                    "message": f"Database execution unavailable: {exc}",
                }

        record = self._thread_pool.submit_tracked_job(_threaded_job_fn)
        return _record_job_submission(
            JobSubmissionResponse(
                job_id=record.job_id,
                status="queued",
                idempotency_key=clean_key,
                idempotency_status="fresh",
                execution_backend="threaded",
            )
        )

    def get_job_status(self, job_id: str) -> JobStatusResponse | None:
        """Retrieve status and result for a Celery or threaded background job."""
        local_rec = self._thread_pool.get_job(job_id)
        if local_rec is not None:
            parsed_res = (
                AnalyticsResponse.model_validate(local_rec.result)
                if local_rec.result is not None
                else None
            )
            return JobStatusResponse(
                job_id=local_rec.job_id,
                status=local_rec.status,  # type: ignore[arg-type]
                execution_backend="threaded",
                result=parsed_res,
                error=local_rec.error,
            )

        if self._settings.execution_mode == "celery":
            try:
                from celery.result import AsyncResult
                from app.workers.celery_app import celery_app

                res = AsyncResult(job_id, app=celery_app)
                if res.state in {"PENDING", "RECEIVED"}:
                    return JobStatusResponse(
                        job_id=job_id,
                        status="queued",
                        execution_backend="celery",
                    )
                if res.state in {"STARTED", "RETRY"}:
                    return JobStatusResponse(
                        job_id=job_id,
                        status="processing",
                        execution_backend="celery",
                    )
                if res.state == "SUCCESS":
                    payload = res.result or {}
                    status_val = payload.get("status", "completed")
                    result_obj = (
                        AnalyticsResponse.model_validate(payload["result"])
                        if payload.get("result")
                        else None
                    )
                    return JobStatusResponse(
                        job_id=job_id,
                        status=status_val,
                        execution_backend="celery",
                        result=result_obj,
                        error=payload.get("error"),
                    )
                return JobStatusResponse(
                    job_id=job_id,
                    status="failed",
                    execution_backend="celery",
                    error={"error": "CeleryTaskFailure", "message": str(res.result)},
                )
            except Exception:
                return None

        return None

    def test_guardrails(self, payload: GuardrailTestRequest) -> GuardrailTestResponse:
        """Dry-run NL and SQL guardrails without touching the database."""
        checks: list[GuardrailCheck] = []
        sanitized_sql: str | None = None
        tables_accessed: list[str] = []
        row_limit = self._settings.db_max_rows

        try:
            if payload.question is not None:
                checks.extend(
                    validate_nl_question(
                        payload.question,
                        max_length=self._settings.max_question_length,
                    )
                )
            if payload.sql_query is not None:
                res = validate_and_sanitize_sql(payload.sql_query, max_rows=self._settings.db_max_rows)
                checks.extend(res.checks)
                sanitized_sql = res.sql
                tables_accessed = res.tables_accessed
                row_limit = res.row_limit_applied
        except GuardrailViolationError as exc:
            return GuardrailTestResponse(
                sanitized_sql=None,
                guardrails=GuardrailReport(
                    allowed=False,
                    read_only_enforced=True,
                    tables_accessed=tables_accessed,
                    row_limit_applied=row_limit,
                    pii_masked=False,
                    blocked_reason=exc.message,
                    checks=checks + exc.checks,
                ),
            )

        return GuardrailTestResponse(
            sanitized_sql=sanitized_sql,
            guardrails=GuardrailReport(
                allowed=True,
                read_only_enforced=True,
                tables_accessed=tables_accessed,
                row_limit_applied=row_limit,
                pii_masked=False,
                blocked_reason=None,
                checks=checks,
            ),
        )

    def get_schema_overview(self) -> SchemaOverviewResponse:
        """Return documented MySQL tables, foreign keys, and active guardrail policies."""
        live_counts = self._executor.get_table_row_counts()

        table_specs: list[TableMetadata] = [
            TableMetadata(
                name="branch",
                description="Bank branches, regional footprint, and branch leadership.",
                row_count=live_counts.get("branch"),
                columns=[
                    ColumnMetadata(name="branch_id", data_type="INT UNSIGNED", nullable=False, key_type="PRI"),
                    ColumnMetadata(name="branch_code", data_type="VARCHAR(16)", nullable=False, key_type="UNI"),
                    ColumnMetadata(name="branch_name", data_type="VARCHAR(120)", nullable=False),
                    ColumnMetadata(name="city", data_type="VARCHAR(80)", nullable=False),
                    ColumnMetadata(name="region", data_type="VARCHAR(60)", nullable=False),
                    ColumnMetadata(name="country", data_type="VARCHAR(60)", nullable=False),
                    ColumnMetadata(name="manager_name", data_type="VARCHAR(100)", nullable=False),
                    ColumnMetadata(name="opened_date", data_type="DATE", nullable=False),
                    ColumnMetadata(name="is_active", data_type="BOOLEAN", nullable=False),
                ],
                foreign_keys=[],
            ),
            TableMetadata(
                name="customer_information",
                description="Customer onboarding applications, segment classification, KYC, and status.",
                row_count=live_counts.get("customer_information"),
                columns=[
                    ColumnMetadata(name="customer_id", data_type="INT UNSIGNED", nullable=False, key_type="PRI"),
                    ColumnMetadata(name="branch_id", data_type="INT UNSIGNED", nullable=False, key_type="MUL"),
                    ColumnMetadata(name="customer_code", data_type="VARCHAR(24)", nullable=False, key_type="UNI"),
                    ColumnMetadata(name="customer_name", data_type="VARCHAR(150)", nullable=False),
                    ColumnMetadata(name="customer_segment", data_type="ENUM('Retail','SME','Corporate')", nullable=False),
                    ColumnMetadata(
                        name="onboarding_status",
                        data_type="ENUM('Approved','Rejected','Pending','Under Review')",
                        nullable=False,
                    ),
                    ColumnMetadata(name="application_date", data_type="DATE", nullable=False),
                    ColumnMetadata(name="onboarding_date", data_type="DATE", nullable=True),
                    ColumnMetadata(name="rejection_reason", data_type="VARCHAR(200)", nullable=True),
                    ColumnMetadata(name="risk_rating", data_type="ENUM('Low','Medium','High')", nullable=False),
                    ColumnMetadata(name="kyc_verified", data_type="BOOLEAN", nullable=False),
                    ColumnMetadata(name="monthly_income_usd", data_type="DECIMAL(14,2)", nullable=False),
                    ColumnMetadata(
                        name="email",
                        data_type="VARCHAR(160)",
                        nullable=False,
                        pii_protected=("email" in PII_COLUMNS),
                    ),
                    ColumnMetadata(
                        name="phone",
                        data_type="VARCHAR(40)",
                        nullable=False,
                        pii_protected=("phone" in PII_COLUMNS),
                    ),
                ],
                foreign_keys=[
                    ForeignKeyMetadata(
                        column="branch_id",
                        references_table="branch",
                        references_column="branch_id",
                    )
                ],
            ),
            TableMetadata(
                name="customer_onboarding",
                description="Onboarding workflow applications, channels, KYC stages, and turnaround days.",
                row_count=live_counts.get("customer_onboarding"),
                columns=[
                    ColumnMetadata(name="onboarding_id", data_type="BIGINT UNSIGNED", nullable=False, key_type="PRI"),
                    ColumnMetadata(name="customer_id", data_type="INT UNSIGNED", nullable=False, key_type="MUL"),
                    ColumnMetadata(name="branch_id", data_type="INT UNSIGNED", nullable=False, key_type="MUL"),
                    ColumnMetadata(name="application_code", data_type="VARCHAR(32)", nullable=False, key_type="UNI"),
                    ColumnMetadata(name="customer_segment", data_type="ENUM('Retail','SME','Corporate')", nullable=False),
                    ColumnMetadata(
                        name="onboarding_status",
                        data_type="ENUM('Approved','Rejected','Pending','Under Review')",
                        nullable=False,
                    ),
                    ColumnMetadata(
                        name="onboarding_channel",
                        data_type="ENUM('Branch','Digital','Partner','Relationship Manager')",
                        nullable=False,
                    ),
                    ColumnMetadata(
                        name="kyc_stage",
                        data_type="ENUM('Submitted','KYC Verified','Compliance Review','Completed','Declined')",
                        nullable=False,
                    ),
                    ColumnMetadata(name="application_date", data_type="DATE", nullable=False),
                    ColumnMetadata(name="decision_date", data_type="DATE", nullable=True),
                    ColumnMetadata(name="processing_days", data_type="INT UNSIGNED", nullable=True),
                    ColumnMetadata(name="rejection_reason", data_type="VARCHAR(200)", nullable=True),
                    ColumnMetadata(name="assigned_officer", data_type="VARCHAR(100)", nullable=True),
                ],
                foreign_keys=[
                    ForeignKeyMetadata(
                        column="customer_id",
                        references_table="customer_information",
                        references_column="customer_id",
                    ),
                    ForeignKeyMetadata(
                        column="branch_id",
                        references_table="branch",
                        references_column="branch_id",
                    ),
                ],
            ),
            TableMetadata(
                name="transaction",
                description="Customer banking transactions linked to customers and branches.",
                row_count=live_counts.get("transaction"),
                columns=[
                    ColumnMetadata(name="transaction_id", data_type="BIGINT UNSIGNED", nullable=False, key_type="PRI"),
                    ColumnMetadata(name="customer_id", data_type="INT UNSIGNED", nullable=False, key_type="MUL"),
                    ColumnMetadata(name="branch_id", data_type="INT UNSIGNED", nullable=False, key_type="MUL"),
                    ColumnMetadata(name="reference_code", data_type="VARCHAR(32)", nullable=False, key_type="UNI"),
                    ColumnMetadata(name="transaction_date", data_type="DATETIME", nullable=False),
                    ColumnMetadata(
                        name="transaction_type",
                        data_type="ENUM('Deposit','Withdrawal','Transfer','Payment','Loan Disbursement','FX')",
                        nullable=False,
                    ),
                    ColumnMetadata(name="amount", data_type="DECIMAL(15,2)", nullable=False),
                    ColumnMetadata(name="currency", data_type="CHAR(3)", nullable=False),
                    ColumnMetadata(name="channel", data_type="ENUM('Mobile','Web','Branch','ATM')", nullable=False),
                    ColumnMetadata(
                        name="status",
                        data_type="ENUM('Completed','Pending','Failed','Reversed')",
                        nullable=False,
                    ),
                    ColumnMetadata(name="description", data_type="VARCHAR(255)", nullable=True),
                ],
                foreign_keys=[
                    ForeignKeyMetadata(
                        column="customer_id",
                        references_table="customer_information",
                        references_column="customer_id",
                    ),
                    ForeignKeyMetadata(
                        column="branch_id",
                        references_table="branch",
                        references_column="branch_id",
                    ),
                ],
            ),
        ]

        policies = [
            "Read-only SELECT / WITH queries only; all DML/DDL/Admin statements blocked.",
            f"Table allowlist enforced: {', '.join(sorted(ALLOWED_TABLES))}.",
            "System schemas (information_schema, mysql, performance_schema, sys) blocked.",
            "Single-statement enforcement: stacked queries, SQL comments, and hex evasion blocked.",
            f"Automatic row cap (LIMIT <= {self._settings.db_max_rows}) and {self._settings.db_query_timeout_ms}ms MySQL execution timeout.",
            "Runtime MySQL connection uses dedicated SELECT-only user + SET SESSION TRANSACTION READ ONLY.",
            f"PII masking enabled for columns: {', '.join(sorted(PII_COLUMNS))}.",
        ]

        return SchemaOverviewResponse(
            database=self._settings.mysql_database,
            allowed_tables=sorted(ALLOWED_TABLES),
            guardrail_policies=policies,
            tables=table_specs,
        )

    @staticmethod
    def get_suggested_questions() -> list[SuggestedQuestion]:
        """Return curated business analytics questions."""
        return [
            SuggestedQuestion(
                category="Onboarding Trends",
                question="Show monthly onboarding applications by customer segment.",
                description="Track Retail, SME, and Corporate application volume over time.",
            ),
            SuggestedQuestion(
                category="Branch Risk & Quality",
                question="Which branches have the highest rejection rate?",
                description="Rank branches by onboarding rejection percentage and volume.",
            ),
            SuggestedQuestion(
                category="Segment Comparison",
                question="Compare retail and SME onboarding volumes.",
                description="Compare total applications, approvals, rejections, and approval rates.",
            ),
            SuggestedQuestion(
                category="Customer Value",
                question="Show the top five customers by transaction value.",
                description="Identify highest-value customers across completed transactions.",
            ),
            SuggestedQuestion(
                category="Channel Mix",
                question="Show transaction volume by channel.",
                description="Analyze completed transactions across Web, Branch, Mobile, and ATM.",
            ),
            SuggestedQuestion(
                category="Rejection Drivers",
                question="What are the most common rejection reasons?",
                description="Break down compliance and KYC reasons behind rejected onboarding.",
            ),
            SuggestedQuestion(
                category="Onboarding Channels",
                question="Show onboarding applications by channel.",
                description="Compare Branch, Digital, Partner, and Relationship Manager turnaround.",
            ),
            SuggestedQuestion(
                category="Transaction Trends",
                question="Show monthly transaction value trends.",
                description="Track completed monthly transaction volume and average ticket size.",
            ),
        ]


_service_singleton: AnalystService | None = None
_service_lock = threading.Lock()


def get_analyst_service() -> AnalystService:
    """Dependency provider returning shared thread-safe AnalystService instance."""
    global _service_singleton
    if _service_singleton is None:
        with _service_lock:
            if _service_singleton is None:
                _service_singleton = AnalystService()
    return _service_singleton
