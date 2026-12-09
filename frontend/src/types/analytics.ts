export type Role = "user" | "assistant";

export interface ConversationMessage {
  role: Role;
  content: string;
}

export interface GuardrailCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface GuardrailReport {
  allowed: boolean;
  read_only_enforced: boolean;
  tables_accessed: string[];
  row_limit_applied: number;
  pii_masked: boolean;
  blocked_reason: string | null;
  checks: GuardrailCheck[];
}

export interface ChartSeries {
  key: string;
  label: string;
  format_type: "number" | "currency" | "percentage";
}

export interface ChartConfig {
  chart_type: "bar" | "grouped_bar" | "line" | "table";
  title: string;
  x_key: string;
  x_label: string;
  series_key: string | null;
  y_series: ChartSeries[];
}

export interface KpiMetric {
  id: string;
  label: string;
  value: string;
  numeric_value: number | null;
  format_type: "number" | "currency" | "percentage" | "text";
  sublabel: string | null;
  tone: "neutral" | "positive" | "warning" | "accent";
}

export interface AnalyticsResponse {
  question: string;
  intent: string;
  engine_used: "semantic_planner" | "openai" | "gemini";
  answer: string;
  highlights: string[];
  kpis: KpiMetric[];
  sql_query: string;
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  execution_time_ms: number;
  chart: ChartConfig | null;
  follow_up_suggestions: string[];
  guardrails: GuardrailReport;
  timestamp: string;
}

export interface InvalidQuestionErrorDetail {
  error: string;
  message: string;
  suggestions: string[];
}

export interface GuardrailErrorDetail {
  error: string;
  message: string;
  guardrails: GuardrailReport;
}

export interface GuardrailTestResponse {
  sanitized_sql: string | null;
  guardrails: GuardrailReport;
}

export interface ColumnMetadata {
  name: string;
  data_type: string;
  nullable: boolean;
  key_type: string | null;
  pii_protected: boolean;
}

export interface ForeignKeyMetadata {
  column: string;
  references_table: string;
  references_column: string;
}

export interface TableMetadata {
  name: string;
  description: string;
  row_count: number | null;
  columns: ColumnMetadata[];
  foreign_keys: ForeignKeyMetadata[];
}

export interface SchemaOverviewResponse {
  database: string;
  allowed_tables: string[];
  guardrail_policies: string[];
  tables: TableMetadata[];
}

export interface SuggestedQuestion {
  category: string;
  question: string;
  description: string;
}

export interface AuditEntry {
  timestamp: string;
  question: string;
  intent: string;
  allowed: boolean;
  blocked_reason: string | null;
  row_count: number;
  execution_time_ms: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  database_connected: boolean;
  read_only_mode: boolean;
  database_name: string;
  llm_provider: string;
  execution_mode?: "threaded" | "celery";
  worker_threads?: number;
  detail: string | null;
}

export interface ChatTurn {
  id: string;
  role: Role;
  question?: string;
  response?: AnalyticsResponse;
  guardrailError?: GuardrailErrorDetail;
  invalidQuestionError?: InvalidQuestionErrorDetail;
  errorMessage?: string;
  retryQuestion?: string;
  retryIdempotencyKey?: string;
  createdAt: string;
}
