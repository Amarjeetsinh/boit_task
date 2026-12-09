import React, { useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  BarChart3,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Copy,
  Download,
  LayoutGrid,
  ShieldCheck,
  Sparkles,
  Table as TableIcon,
} from "lucide-react";
import type { AnalyticsResponse } from "../types/analytics";
import {
  copyText,
  downloadCsv,
  rowsToCsv,
  slugifyFilename,
} from "../utils/exportUtils";
import { DataChart } from "./DataChart";
import { KpiCards } from "./KpiCards";

interface AnswerCardProps {
  data: AnalyticsResponse;
  onFollowUpClick: (question: string) => void;
}

function formatCell(col: string, val: unknown): string {
  if (val === null || val === undefined) return "—";
  if (typeof val === "number") {
    const lower = col.toLowerCase();
    if (lower.includes("pct") || lower.includes("rate") || lower.includes("share")) {
      return `${val.toFixed(2)}%`;
    }
    if (lower.includes("value") || lower.includes("amount") || lower.includes("income")) {
      return `$${val.toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`;
    }
    return val.toLocaleString();
  }
  return String(val);
}

function isNumericCol(col: string, rows: Record<string, unknown>[]): boolean {
  if (!rows.length) return false;
  return typeof rows[0][col] === "number";
}

export const AnswerCard: React.FC<AnswerCardProps> = ({ data, onFollowUpClick }) => {
  const [viewMode, setViewMode] = useState<"all" | "kpis" | "chart" | "table">("all");
  const [showSql, setShowSql] = useState(false);
  const [showGuardrails, setShowGuardrails] = useState(false);
  const [copiedAnswer, setCopiedAnswer] = useState(false);
  const [copiedSql, setCopiedSql] = useState(false);
  const [copiedDataMsg, setCopiedDataMsg] = useState<string | null>(null);
  const [sortConfig, setSortConfig] = useState<{
    col: string;
    dir: "asc" | "desc";
  } | null>(null);

  const sortedRows = useMemo(() => {
    if (!sortConfig) return data.rows;
    const { col, dir } = sortConfig;
    const copy = [...data.rows];
    copy.sort((a, b) => {
      const av = a[col];
      const bv = b[col];
      if (av === bv) return 0;
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === "number" && typeof bv === "number") {
        return dir === "asc" ? av - bv : bv - av;
      }
      const res = String(av).localeCompare(String(bv));
      return dir === "asc" ? res : -res;
    });
    return copy;
  }, [data.rows, sortConfig]);

  const toggleSort = (col: string) => {
    setSortConfig((prev) => {
      if (!prev || prev.col !== col) return { col, dir: "desc" };
      if (prev.dir === "desc") return { col, dir: "asc" };
      return null;
    });
  };

  const handleCopyAnswer = async () => {
    const lines = [data.answer];
    if (data.highlights.length > 0) {
      lines.push("", ...data.highlights.map((h) => `• ${h}`));
    }
    const ok = await copyText(lines.join("\n"));
    if (ok) {
      setCopiedAnswer(true);
      setTimeout(() => setCopiedAnswer(false), 1800);
    }
  };

  const handleCopySql = async () => {
    const ok = await copyText(data.sql_query);
    if (ok) {
      setCopiedSql(true);
      setTimeout(() => setCopiedSql(false), 1800);
    }
  };

  const handleCopyCsv = async () => {
    const ok = await copyText(rowsToCsv(data.columns, sortedRows));
    setCopiedDataMsg(ok ? "Copied CSV" : "Copy Failed");
    setTimeout(() => setCopiedDataMsg(null), 1800);
  };

  const handleCopyJson = async () => {
    const ok = await copyText(JSON.stringify(sortedRows, null, 2));
    setCopiedDataMsg(ok ? "Copied JSON" : "Copy Failed");
    setTimeout(() => setCopiedDataMsg(null), 1800);
  };

  const handleDownloadCsv = () => {
    const base = slugifyFilename(data.question);
    downloadCsv(data.columns, sortedRows, `${base}.csv`);
  };

  return (
    <div className="answer-card">
      {/* Executive Answer */}
      <div className="answer-summary">
        <div className="answer-top-row">
          <div className="answer-badge-row">
            <span className="intent-pill">
              <Sparkles size={13} />
              {data.intent.replace(/_/g, " ")}
            </span>
            <span className="guardrail-pill-ok">
              <ShieldCheck size={13} />
              SELECT / WITH Guardrails Passed
            </span>
            <span className="meta-pill">
              {data.row_count} rows · {data.execution_time_ms} ms
            </span>
            {data.guardrails.tables_accessed.length > 0 && (
              <span className="meta-pill">
                Tables: {data.guardrails.tables_accessed.join(", ")}
              </span>
            )}
          </div>

          <button
            type="button"
            className="mini-action-btn"
            onClick={() => void handleCopyAnswer()}
            title="Copy textual answer and highlights"
          >
            {copiedAnswer ? <Check size={12} /> : <Copy size={12} />}
            {copiedAnswer ? "Copied Answer" : "Copy Answer"}
          </button>
        </div>

        <p className="answer-text">{data.answer}</p>

        {data.highlights.length > 0 && (
          <ul className="highlights-list">
            {data.highlights.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        )}
      </div>

      {/* View Switcher */}
      {(data.rows.length > 0 || data.kpis.length > 0) && (
        <div className="view-toolbar">
          <div className="view-tabs">
            <button
              type="button"
              className={viewMode === "all" ? "tab-btn active" : "tab-btn"}
              onClick={() => setViewMode("all")}
            >
              All Outputs
            </button>
            {data.kpis.length > 0 && (
              <button
                type="button"
                className={viewMode === "kpis" ? "tab-btn active" : "tab-btn"}
                onClick={() => setViewMode("kpis")}
              >
                <LayoutGrid size={14} /> KPIs ({data.kpis.length})
              </button>
            )}
            {data.chart && (
              <button
                type="button"
                className={viewMode === "chart" ? "tab-btn active" : "tab-btn"}
                onClick={() => setViewMode("chart")}
              >
                <BarChart3 size={14} /> Chart
              </button>
            )}
            {data.rows.length > 0 && (
              <button
                type="button"
                className={viewMode === "table" ? "tab-btn active" : "tab-btn"}
                onClick={() => setViewMode("table")}
              >
                <TableIcon size={14} /> Table ({data.row_count})
              </button>
            )}
          </div>

          <div className="toolbar-actions">
            <button
              type="button"
              className="ghost-btn"
              onClick={() => setShowSql((prev) => !prev)}
            >
              <Code2 size={14} />
              {showSql ? "Hide SQL" : "View SQL"}
              {showSql ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            </button>
            <button
              type="button"
              className="ghost-btn"
              onClick={() => setShowGuardrails((prev) => !prev)}
            >
              <ShieldCheck size={14} />
              Guardrails ({data.guardrails.checks.length})
              {showGuardrails ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            </button>
          </div>
        </div>
      )}

      {/* Collapsible SQL */}
      {showSql && (
        <div className="sql-drawer">
          <div className="sql-drawer-header">
            <span>
              Generated MySQL Query (SELECT / WITH Only · LIMIT{" "}
              {data.guardrails.row_limit_applied})
            </span>
            <button
              type="button"
              className="copy-btn"
              onClick={() => void handleCopySql()}
            >
              {copiedSql ? <Check size={13} /> : <Copy size={13} />}
              {copiedSql ? "Copied" : "Copy SQL"}
            </button>
          </div>
          <pre className="sql-code">
            <code>{data.sql_query}</code>
          </pre>
        </div>
      )}

      {/* Collapsible Guardrails Detail */}
      {showGuardrails && (
        <div className="guardrail-drawer">
          <div className="guardrail-drawer-title">
            Database Guardrail Verification Trail
          </div>
          <div className="guardrail-checks-grid">
            {data.guardrails.checks.map((chk, idx) => (
              <div key={idx} className="guardrail-check-item">
                <CheckCircle2 size={15} className="check-pass-icon" />
                <div>
                  <div className="check-name">{chk.name}</div>
                  <div className="check-detail">{chk.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* KPI Cards */}
      {data.kpis.length > 0 && (viewMode === "all" || viewMode === "kpis") && (
        <KpiCards kpis={data.kpis} title={data.question} />
      )}

      {/* Interactive & Downloadable Chart */}
      {data.chart && (viewMode === "all" || viewMode === "chart") && (
        <DataChart chart={data.chart} rows={data.rows} />
      )}

      {/* Sortable & Exportable Data Table */}
      {data.rows.length > 0 && (viewMode === "all" || viewMode === "table") && (
        <div className="table-block">
          <div className="table-toolbar">
            <span className="table-toolbar-title">
              Data Table (click column headers to sort)
            </span>
            <div className="export-btn-group">
              <button
                type="button"
                className="mini-action-btn"
                onClick={() => void handleCopyCsv()}
              >
                {copiedDataMsg === "Copied CSV" ? <Check size={12} /> : <Copy size={12} />}
                {copiedDataMsg === "Copied CSV" ? "Copied CSV" : "Copy CSV"}
              </button>
              <button
                type="button"
                className="mini-action-btn"
                onClick={() => void handleCopyJson()}
              >
                {copiedDataMsg === "Copied JSON" ? <Check size={12} /> : <Copy size={12} />}
                {copiedDataMsg === "Copied JSON" ? "Copied JSON" : "Copy JSON"}
              </button>
              <button
                type="button"
                className="mini-action-btn"
                onClick={handleDownloadCsv}
              >
                <Download size={12} />
                Download CSV
              </button>
            </div>
          </div>

          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  {data.columns.map((col) => {
                    const isNum = isNumericCol(col, data.rows);
                    const isSorted = sortConfig?.col === col;
                    return (
                      <th key={col} className={isNum ? "num-col" : undefined}>
                        <button
                          type="button"
                          className={`sort-header-btn ${isNum ? "num" : ""}`}
                          onClick={() => toggleSort(col)}
                        >
                          <span>{col.replace(/_/g, " ")}</span>
                          {isSorted ? (
                            sortConfig.dir === "asc" ? (
                              <ArrowUp size={12} />
                            ) : (
                              <ArrowDown size={12} />
                            )
                          ) : (
                            <ArrowUpDown size={11} className="sort-idle-icon" />
                          )}
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {sortedRows.map((row, rIdx) => (
                  <tr key={rIdx}>
                    {data.columns.map((col) => (
                      <td
                        key={col}
                        className={isNumericCol(col, data.rows) ? "num-col" : undefined}
                      >
                        {formatCell(col, row[col])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {data.truncated && (
              <div className="truncated-note">
                Results capped at {data.guardrails.row_limit_applied} rows by database guardrail policy.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Follow-up Suggestions */}
      {data.follow_up_suggestions.length > 0 && (
        <div className="followup-row">
          <span className="followup-label">Next questions:</span>
          {data.follow_up_suggestions.map((q) => (
            <button
              key={q}
              type="button"
              className="followup-chip"
              onClick={() => onFollowUpClick(q)}
            >
              {q}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};
