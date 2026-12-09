import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  HelpCircle,
  Loader2,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
  User,
} from "lucide-react";
import {
  ApiGuardrailError,
  ApiInvalidQuestionError,
  apiClient,
} from "./api/client";
import { AnswerCard } from "./components/AnswerCard";
import { GuardrailInspectorModal } from "./components/GuardrailInspectorModal";
import { Sidebar } from "./components/Sidebar";
import type {
  AuditEntry,
  ChatTurn,
  ConversationMessage,
  HealthResponse,
  SuggestedQuestion,
} from "./types/analytics";

const DEFAULT_SUGGESTIONS: SuggestedQuestion[] = [
  {
    category: "Onboarding Trends",
    question: "Show monthly onboarding applications by customer segment.",
    description: "Track Retail, SME, and Corporate application volume over time.",
  },
  {
    category: "Branch Risk & Quality",
    question: "Which branches have the highest rejection rate?",
    description: "Rank branches by onboarding rejection percentage and volume.",
  },
  {
    category: "Segment Comparison",
    question: "Compare retail and SME onboarding volumes.",
    description: "Compare total applications, approvals, rejections, and approval rates.",
  },
  {
    category: "Customer Value",
    question: "Show the top five customers by transaction value.",
    description: "Identify highest-value customers across completed transactions.",
  },
];

export const App: React.FC = () => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [guardrailPolicies, setGuardrailPolicies] = useState<string[]>([]);
  const [suggestions, setSuggestions] = useState<SuggestedQuestion[]>(DEFAULT_SUGGESTIONS);
  const [audits, setAudits] = useState<AuditEntry[]>([]);

  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [inputValue, setInputValue] = useState<string>("");
  const [inputHint, setInputHint] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isTesterOpen, setIsTesterOpen] = useState<boolean>(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadMetadata = async () => {
    try {
      const [h, s, sug, aud] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getSchema(),
        apiClient.getSuggestions(),
        apiClient.getAuditLog(),
      ]);
      setHealth(h);
      setGuardrailPolicies(s.guardrail_policies);
      if (sug.length > 0) setSuggestions(sug);
      setAudits(aud);
    } catch {
      // Backend might still be starting up; keep UI usable
    }
  };

  const refreshAudit = async () => {
    try {
      const aud = await apiClient.getAuditLog();
      setAudits(aud);
    } catch {
      // Ignore transient errors
    }
  };

  useEffect(() => {
    void loadMetadata();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, isSubmitting]);

  const submitQuestion = async (rawQuestion: string, existingIdempotencyKey?: string) => {
    const question = rawQuestion.trim();
    if (isSubmitting) return;

    if (question.length < 3) {
      setInputHint("Please enter a business question of at least 3 characters.");
      return;
    }

    setInputHint(null);
    const idempotencyKey =
      existingIdempotencyKey ||
      (typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `req-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);

    const history: ConversationMessage[] = [];
    for (const t of turns.slice(-6)) {
      if (t.role === "user" && t.question && t.question.trim().length > 0) {
        history.push({ role: "user", content: t.question.trim().slice(0, 9500) });
      } else if (t.role === "assistant" && t.response?.answer && t.response.answer.trim().length > 0) {
        history.push({ role: "assistant", content: t.response.answer.trim().slice(0, 9500) });
      }
    }

    const userTurnId = `u-${Date.now()}`;
    const assistantTurnId = `a-${Date.now() + 1}`;

    setTurns((prev) => [
      ...prev,
      {
        id: userTurnId,
        role: "user",
        question,
        createdAt: new Date().toISOString(),
      },
    ]);
    setInputValue("");
    setIsSubmitting(true);

    try {
      const response = await apiClient.askQuestion(question, history, idempotencyKey);
      setTurns((prev) => [
        ...prev,
        {
          id: assistantTurnId,
          role: "assistant",
          response,
          createdAt: new Date().toISOString(),
        },
      ]);
    } catch (err) {
      if (err instanceof ApiGuardrailError) {
        setTurns((prev) => [
          ...prev,
          {
            id: assistantTurnId,
            role: "assistant",
            guardrailError: err.detail,
            createdAt: new Date().toISOString(),
          },
        ]);
      } else if (err instanceof ApiInvalidQuestionError) {
        setTurns((prev) => [
          ...prev,
          {
            id: assistantTurnId,
            role: "assistant",
            invalidQuestionError: err.detail,
            createdAt: new Date().toISOString(),
          },
        ]);
      } else {
        setTurns((prev) => [
          ...prev,
          {
            id: assistantTurnId,
            role: "assistant",
            errorMessage:
              err instanceof Error ? err.message : "Unexpected error querying analyst API.",
            retryQuestion: question,
            retryIdempotencyKey: idempotencyKey,
            createdAt: new Date().toISOString(),
          },
        ]);
      }
    } finally {
      setIsSubmitting(false);
      void refreshAudit();
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void submitQuestion(inputValue);
  };

  return (
    <div className="app-shell">
      <Sidebar
        health={health}
        guardrailPolicies={guardrailPolicies}
        audits={audits}
        onOpenGuardrailTester={() => setIsTesterOpen(true)}
        onRefreshAudit={() => void refreshAudit()}
      />

      <main className="main-workspace">
        <header className="topbar">
          <div>
            <h2>Business Analytics Workspace</h2>
            <p>
              Ask natural-language business questions and get structured answers from MySQL.
            </p>
          </div>
          {turns.length > 0 && (
            <button
              type="button"
              className="clear-chat-btn"
              onClick={() => setTurns([])}
            >
              <Trash2 size={14} />
              New Session
            </button>
          )}
        </header>

        <section className="chat-scroll-area">
          {turns.length === 0 ? (
            <div className="welcome-panel">
              <div className="welcome-hero">
                <div className="hero-badge">
                  <Sparkles size={14} />
                  Natural Language → Guarded MySQL → Structured Insights
                </div>
                <h3>Ask a question about onboarding, branches, or transactions</h3>
                <p>
                  Every question is screened by prompt & AST SQL guardrails and executed
                  inside a read-only MySQL session with automatic row limits and PII masking.
                </p>
              </div>

              <div className="starter-grid">
                {suggestions.map((item) => (
                  <button
                    key={item.question}
                    type="button"
                    className="starter-card"
                    onClick={() => void submitQuestion(item.question)}
                  >
                    <span className="starter-cat">{item.category}</span>
                    <span className="starter-q">{item.question}</span>
                    <span className="starter-desc">{item.description}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="conversation-thread">
              {turns.map((turn) => {
                if (turn.role === "user") {
                  return (
                    <div key={turn.id} className="turn-row user-row">
                      <div className="avatar user-avatar">
                        <User size={16} />
                      </div>
                      <div className="user-bubble">{turn.question}</div>
                    </div>
                  );
                }

                return (
                  <div key={turn.id} className="turn-row assistant-row">
                    <div className="avatar assistant-avatar">
                      <Bot size={16} />
                    </div>
                    <div className="assistant-content">
                      {turn.response && (
                        <AnswerCard
                          data={turn.response}
                          onFollowUpClick={(q) => void submitQuestion(q)}
                        />
                      )}

                      {turn.invalidQuestionError && (
                        <div className="invalid-question-card">
                          <div className="invalid-header">
                            <HelpCircle size={18} />
                            <span>Unable to Map Question to Business Data</span>
                          </div>
                          <p>{turn.invalidQuestionError.message}</p>
                          <div className="followup-row">
                            <span className="followup-label">Try asking:</span>
                            {turn.invalidQuestionError.suggestions.map((q) => (
                              <button
                                key={q}
                                type="button"
                                className="followup-chip"
                                onClick={() => void submitQuestion(q)}
                              >
                                {q}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      {turn.guardrailError && (
                        <div className="guardrail-blocked-card">
                          <div className="blocked-header">
                            <ShieldAlert size={18} />
                            <span>Blocked by Database Guardrails</span>
                          </div>
                          <p>{turn.guardrailError.message}</p>
                          <div className="blocked-checks">
                            {turn.guardrailError.guardrails.checks.map((c, idx) => (
                              <span
                                key={idx}
                                className={c.passed ? "chk-pill pass" : "chk-pill fail"}
                              >
                                {c.name}: {c.passed ? "PASS" : "BLOCKED"}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      {turn.errorMessage && (
                        <div className="error-card">
                          <AlertTriangle size={18} />
                          <div className="error-body">
                            <strong>Technical Error</strong>
                            <p>{turn.errorMessage}</p>
                            {turn.retryQuestion && (
                              <button
                                type="button"
                                className="retry-btn"
                                onClick={() =>
                                  void submitQuestion(
                                    turn.retryQuestion!,
                                    turn.retryIdempotencyKey
                                  )
                                }
                              >
                                <RefreshCw size={13} />
                                Retry Query
                              </button>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {isSubmitting && (
                <div className="turn-row assistant-row">
                  <div className="avatar assistant-avatar">
                    <Bot size={16} />
                  </div>
                  <div className="loading-card">
                    <Loader2 size={18} className="spin" />
                    <span>
                      Validating guardrails, generating MySQL query, and synthesizing insights...
                    </span>
                  </div>
                </div>
              )}

              <div ref={bottomRef} />
            </div>
          )}
        </section>

        <footer className="composer-bar">
          {inputHint && <div className="composer-hint">{inputHint}</div>}
          <form className="composer-form" onSubmit={handleSubmit}>
            <input
              type="text"
              value={inputValue}
              onChange={(e) => {
                setInputValue(e.target.value);
                if (inputHint) setInputHint(null);
              }}
              placeholder="Ask a business question (e.g., Which branches have the highest rejection rate?)"
              maxLength={500}
              disabled={isSubmitting}
            />
            <button type="submit" className="send-btn" disabled={isSubmitting}>
              {isSubmitting ? <Loader2 size={16} className="spin" /> : <Send size={16} />}
              Analyze
            </button>
          </form>
        </footer>
      </main>

      <GuardrailInspectorModal
        isOpen={isTesterOpen}
        onClose={() => setIsTesterOpen(false)}
      />
    </div>
  );
};

export default App;
