import type {
  AnalyticsResponse,
  AuditEntry,
  ConversationMessage,
  GuardrailErrorDetail,
  GuardrailTestResponse,
  HealthResponse,
  InvalidQuestionErrorDetail,
  SchemaOverviewResponse,
  SuggestedQuestion,
} from "../types/analytics";

const API_BASE = "/api";

export class ApiGuardrailError extends Error {
  public readonly detail: GuardrailErrorDetail;

  constructor(detail: GuardrailErrorDetail) {
    super(detail.message);
    this.name = "ApiGuardrailError";
    this.detail = detail;
  }
}

export class ApiInvalidQuestionError extends Error {
  public readonly detail: InvalidQuestionErrorDetail;

  constructor(detail: InvalidQuestionErrorDetail) {
    super(detail.message);
    this.name = "ApiInvalidQuestionError";
    this.detail = detail;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new Error(
      "Unable to reach the backend API server. Verify FastAPI is running on port 8000."
    );
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      throw new Error(`Request failed (${response.status} ${response.statusText})`);
    }

    if (
      response.status === 403 &&
      payload &&
      typeof payload === "object" &&
      "detail" in payload &&
      typeof (payload as { detail: unknown }).detail === "object"
    ) {
      const detail = (payload as { detail: GuardrailErrorDetail }).detail;
      if (detail && detail.guardrails) {
        throw new ApiGuardrailError(detail);
      }
    }

    if (
      response.status === 400 &&
      payload &&
      typeof payload === "object" &&
      "detail" in payload &&
      typeof (payload as { detail: unknown }).detail === "object"
    ) {
      const detail = (payload as { detail: InvalidQuestionErrorDetail }).detail;
      if (detail && detail.error === "InvalidQuestion") {
        throw new ApiInvalidQuestionError(detail);
      }
    }

    if (payload && typeof payload === "object" && "message" in payload) {
      const msg = String((payload as { message: unknown }).message);
      if ("detail" in payload && Array.isArray((payload as { detail: unknown }).detail)) {
        throw new Error(`${msg} (${JSON.stringify((payload as { detail: unknown }).detail)})`);
      }
      throw new Error(msg);
    }

    if (
      payload &&
      typeof payload === "object" &&
      "detail" in payload &&
      typeof (payload as { detail: unknown }).detail === "object" &&
      (payload as { detail: { message?: unknown } }).detail !== null &&
      "message" in (payload as { detail: Record<string, unknown> }).detail
    ) {
      throw new Error(String((payload as { detail: { message: unknown } }).detail.message));
    }

    const detailMsg =
      payload && typeof payload === "object" && "detail" in payload
        ? typeof (payload as { detail: unknown }).detail === "string"
          ? (payload as { detail: string }).detail
          : JSON.stringify((payload as { detail: unknown }).detail)
        : `HTTP ${response.status}`;

    throw new Error(detailMsg);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/health");
  },
  getSchema(): Promise<SchemaOverviewResponse> {
    return requestJson<SchemaOverviewResponse>("/schema");
  },
  getSuggestions(): Promise<SuggestedQuestion[]> {
    return requestJson<SuggestedQuestion[]>("/suggestions");
  },
  getAuditLog(): Promise<AuditEntry[]> {
    return requestJson<AuditEntry[]>("/audit");
  },
  askQuestion(
    question: string,
    conversationHistory: ConversationMessage[],
    idempotencyKey?: string
  ): Promise<AnalyticsResponse> {
    const key =
      idempotencyKey ||
      (typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);

    return requestJson<AnalyticsResponse>("/ask", {
      method: "POST",
      headers: {
        "Idempotency-Key": key,
      },
      body: JSON.stringify({
        question,
        conversation_history: conversationHistory,
      }),
    });
  },
  testGuardrails(payload: {
    question?: string;
    sql_query?: string;
  }): Promise<GuardrailTestResponse> {
    return requestJson<GuardrailTestResponse>("/guardrails/check", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};
