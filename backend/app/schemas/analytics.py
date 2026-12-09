"""Strict Pydantic schemas for API request/response validation."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConversationMessage(BaseModel):
    """Prior turn passed for contextual follow-up questions."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=10000)


class QuestionRequest(BaseModel):
    """Incoming natural language analytics question."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Natural language business question to answer from MySQL data.",
        examples=["Show monthly onboarding applications by customer segment."],
    )
    conversation_history: list[ConversationMessage] = Field(
        default_factory=list,
        max_length=10,
        description="Optional recent conversation turns for context.",
    )

    @field_validator("conversation_history", mode="before")
    @classmethod
    def _default_history_if_none(cls, value: Any) -> Any:
        return [] if value is None else value

    @field_validator("question")
    @classmethod
    def _clean_question(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 3:
            raise ValueError("Question must contain at least 3 non-whitespace characters.")
        return cleaned


class GuardrailCheck(BaseModel):
    """Individual guardrail check outcome."""

    model_config = ConfigDict(extra="forbid")

    name: str
    passed: bool
    detail: str


class GuardrailReport(BaseModel):
    """Summary of all NL and SQL database guardrails evaluated for a request."""

    model_config = ConfigDict(extra="forbid")

    allowed: bool
    read_only_enforced: bool = True
    tables_accessed: list[str] = Field(default_factory=list)
    row_limit_applied: int
    pii_masked: bool = False
    blocked_reason: str | None = None
    checks: list[GuardrailCheck] = Field(default_factory=list)


class ChartSeries(BaseModel):
    """A numeric metric series rendered in charts."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    format_type: Literal["number", "currency", "percentage"] = "number"


class ChartConfig(BaseModel):
    """Visualization hint computed from query result shape."""

    model_config = ConfigDict(extra="forbid")

    chart_type: Literal["bar", "grouped_bar", "line", "table"]
    title: str
    x_key: str
    x_label: str
    series_key: str | None = None
    y_series: list[ChartSeries] = Field(default_factory=list)


class KpiMetric(BaseModel):
    """Summary KPI card derived directly from query result rows."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    value: str
    numeric_value: float | None = None
    format_type: Literal["number", "currency", "percentage", "text"] = "text"
    sublabel: str | None = None
    tone: Literal["neutral", "positive", "warning", "accent"] = "neutral"


class AnalyticsResponse(BaseModel):
    """Structured conversational analytics response grounded in MySQL query results."""

    model_config = ConfigDict(extra="forbid")

    question: str
    intent: str
    engine_used: Literal["semantic_planner", "openai", "gemini"]
    answer: str
    highlights: list[str] = Field(default_factory=list)
    kpis: list[KpiMetric] = Field(default_factory=list)
    sql_query: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = Field(ge=0)
    truncated: bool = False
    execution_time_ms: float = Field(ge=0.0)
    chart: ChartConfig | None = None
    follow_up_suggestions: list[str] = Field(default_factory=list)
    guardrails: GuardrailReport
    timestamp: datetime


class GuardrailErrorResponse(BaseModel):
    """Structured error returned when a prompt or SQL query violates database guardrails."""

    model_config = ConfigDict(extra="forbid")

    error: str = "GuardrailPolicyViolation"
    message: str
    guardrails: GuardrailReport


class GuardrailTestRequest(BaseModel):
    """Payload for interactively testing NL and SQL guardrails."""

    model_config = ConfigDict(extra="forbid")

    question: str | None = Field(default=None, max_length=500)
    sql_query: str | None = Field(default=None, max_length=2000)


class GuardrailTestResponse(BaseModel):
    """Outcome of dry-run guardrail validation (no DB execution)."""

    model_config = ConfigDict(extra="forbid")

    sanitized_sql: str | None = None
    guardrails: GuardrailReport


class ColumnMetadata(BaseModel):
    """Schema metadata for a table column."""

    model_config = ConfigDict(extra="forbid")

    name: str
    data_type: str
    nullable: bool
    key_type: str | None = None
    pii_protected: bool = False


class ForeignKeyMetadata(BaseModel):
    """Foreign key relationship metadata."""

    model_config = ConfigDict(extra="forbid")

    column: str
    references_table: str
    references_column: str


class TableMetadata(BaseModel):
    """Table schema metadata returned to the frontend data catalog."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    row_count: int | None = None
    columns: list[ColumnMetadata]
    foreign_keys: list[ForeignKeyMetadata] = Field(default_factory=list)


class SchemaOverviewResponse(BaseModel):
    """Database schema and active guardrail policy summary."""

    model_config = ConfigDict(extra="forbid")

    database: str
    allowed_tables: list[str]
    guardrail_policies: list[str]
    tables: list[TableMetadata]


class SuggestedQuestion(BaseModel):
    """Curated example prompt shown in the UI."""

    model_config = ConfigDict(extra="forbid")

    category: str
    question: str
    description: str


class AuditEntry(BaseModel):
    """In-memory recent query audit record."""

    model_config = ConfigDict(extra="forbid")

    timestamp: datetime
    question: str
    intent: str
    allowed: bool
    blocked_reason: str | None = None
    row_count: int = 0
    execution_time_ms: float = 0.0


class HealthResponse(BaseModel):
    """API and MySQL readiness status."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"]
    database_connected: bool
    read_only_mode: bool
    database_name: str
    llm_provider: str
    execution_mode: Literal["threaded", "celery"] = "threaded"
    worker_threads: int = 8
    detail: str | None = None


class JobSubmissionResponse(BaseModel):
    """Response returned when submitting an asynchronous analytics job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: Literal["queued", "processing", "completed"]
    idempotency_key: str | None = None
    idempotency_status: Literal["fresh", "replayed", "coalesced"] = "fresh"
    execution_backend: Literal["celery", "threaded"]
    result: AnalyticsResponse | None = None


class JobStatusResponse(BaseModel):
    """Polling response for an asynchronous analytics job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: Literal["queued", "processing", "completed", "failed", "blocked", "invalid_question"]
    execution_backend: Literal["celery", "threaded"]
    result: AnalyticsResponse | None = None
    error: dict[str, Any] | None = None


class IdempotencyConflictResponse(BaseModel):
    """Structured 409 error when an Idempotency-Key conflicts with payload or in-flight state."""

    model_config = ConfigDict(extra="forbid")

    error: str = "IdempotencyConflict"
    message: str
    idempotency_key: str
