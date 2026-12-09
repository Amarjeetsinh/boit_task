import React, { useState } from "react";
import {
  Database,
  Shield,
  ShieldAlert,
  Lock,
  Activity,
  FlaskConical,
} from "lucide-react";
import type { AuditEntry, HealthResponse } from "../types/analytics";

interface SidebarProps {
  health: HealthResponse | null;
  guardrailPolicies: string[];
  audits: AuditEntry[];
  onOpenGuardrailTester: () => void;
  onRefreshAudit: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  health,
  guardrailPolicies,
  audits,
  onOpenGuardrailTester,
  onRefreshAudit,
}) => {
  const [showAudit, setShowAudit] = useState<boolean>(false);

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-icon">
          <Database size={20} />
        </div>
        <div>
          <h1>Conversational Analyst</h1>
          <p>MySQL Business Intelligence</p>
        </div>
      </div>

      {/* Live DB Status */}
      <div className="sidebar-section">
        <div className="section-label">Connection & Guardrail Mode</div>
        <div className="status-card">
          <div className="status-row">
            <span
              className={`status-dot ${
                health?.database_connected ? "online" : "offline"
              }`}
            />
            <span className="status-title">
              {health?.database_connected ? "MySQL Connected" : "MySQL Offline / Check Config"}
            </span>
          </div>
          <div className="status-meta">
            <span>Database: {health?.database_name ?? "conversational_analyst"}</span>
            <span className="readonly-badge">
              <Lock size={11} />
              READ-ONLY
            </span>
          </div>
          {health && !health.database_connected && health.detail && (
            <div className="status-warning">{health.detail}</div>
          )}
        </div>
      </div>

      {/* Active Guardrail Policies */}
      <div className="sidebar-section">
        <div className="section-label">Active Database Guardrails</div>
        <ul className="policy-list">
          {guardrailPolicies.slice(0, 5).map((policy, idx) => (
            <li key={idx}>
              <Shield size={13} className="policy-icon" />
              <span>{policy}</span>
            </li>
          ))}
        </ul>

        <div className="sidebar-actions">
          <button
            type="button"
            className="tester-btn"
            onClick={onOpenGuardrailTester}
          >
            <FlaskConical size={15} />
            Test SQL / NL Guardrails
          </button>

          <button
            type="button"
            className="audit-toggle-btn"
            onClick={() => {
              if (!showAudit) onRefreshAudit();
              setShowAudit((prev) => !prev);
            }}
          >
            <Activity size={14} />
            {showAudit ? "Hide Audit Trail" : `Recent Audit Trail (${audits.length})`}
          </button>
        </div>

        {showAudit && (
          <div className="audit-drawer">
            {audits.length === 0 ? (
              <div className="audit-empty">No queries logged yet in this session.</div>
            ) : (
              audits.slice(0, 8).map((entry, idx) => (
                <div key={idx} className="audit-row">
                  <div className="audit-row-top">
                    {entry.allowed ? (
                      <Shield size={12} className="audit-ok" />
                    ) : (
                      <ShieldAlert size={12} className="audit-blocked" />
                    )}
                    <span className="audit-q">{entry.question}</span>
                  </div>
                  <div className="audit-meta">
                    {entry.allowed
                      ? `${entry.row_count} rows · ${entry.execution_time_ms} ms`
                      : `Blocked: ${entry.blocked_reason}`}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </aside>
  );
};
