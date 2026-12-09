import React, { useState } from "react";
import { Check, Copy, Download, FileSpreadsheet, Info } from "lucide-react";
import type { KpiMetric } from "../types/analytics";
import {
  copyText,
  downloadCsv,
  downloadKpiCardsPng,
  kpiCardsToPngBlob,
  slugifyFilename,
} from "../utils/exportUtils";

interface KpiCardsProps {
  kpis: KpiMetric[];
  title: string;
}

export const KpiCards: React.FC<KpiCardsProps> = ({ kpis, title }) => {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [copiedState, setCopiedState] = useState<string | null>(null);

  if (!kpis.length) return null;

  const selectedKpi = kpis.find((k) => k.id === selectedId) ?? null;

  const handleCopyKpis = async () => {
    const summaryText = kpis
      .map((k) => `${k.label}: ${k.value}${k.sublabel ? ` (${k.sublabel})` : ""}`)
      .join("\n");

    let copied = false;
    try {
      if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
        const blob = await kpiCardsToPngBlob(kpis, title);
        await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
        copied = true;
      }
    } catch {
      copied = false;
    }

    if (!copied) {
      copied = await copyText(summaryText);
      setCopiedState(copied ? "Copied Text" : "Copy Failed");
    } else {
      setCopiedState("Copied PNG");
    }
    setTimeout(() => setCopiedState(null), 1800);
  };

  const handleDownloadPng = async () => {
    try {
      const base = slugifyFilename(title);
      await downloadKpiCardsPng(kpis, title, `${base}-kpis.png`);
    } catch {
      setCopiedState("Export Failed");
      setTimeout(() => setCopiedState(null), 1800);
    }
  };

  const handleDownloadCsv = () => {
    const base = slugifyFilename(title);
    const cols = ["label", "value", "numeric_value", "format_type", "sublabel"];
    const rows = kpis.map((k) => ({
      label: k.label,
      value: k.value,
      numeric_value: k.numeric_value ?? "",
      format_type: k.format_type,
      sublabel: k.sublabel ?? "",
    }));
    downloadCsv(cols, rows, `${base}-kpis.csv`);
  };

  return (
    <div className="kpi-section">
      <div className="kpi-header">
        <span className="kpi-section-title">Key Performance Indicators (click card to inspect)</span>
        <div className="export-btn-group">
          <button type="button" className="mini-action-btn" onClick={() => void handleCopyKpis()}>
            {copiedState ? <Check size={12} /> : <Copy size={12} />}
            {copiedState ?? "Copy KPIs"}
          </button>
          <button type="button" className="mini-action-btn" onClick={() => void handleDownloadPng()}>
            <Download size={12} />
            PNG
          </button>
          <button type="button" className="mini-action-btn" onClick={handleDownloadCsv}>
            <FileSpreadsheet size={12} />
            CSV
          </button>
        </div>
      </div>

      <div className="kpi-grid">
        {kpis.map((kpi) => {
          const isSelected = selectedId === kpi.id;
          return (
            <button
              key={kpi.id}
              type="button"
              className={`kpi-card tone-${kpi.tone} ${isSelected ? "selected" : ""}`}
              onClick={() => setSelectedId(isSelected ? null : kpi.id)}
              title="Click to inspect KPI details"
            >
              <span className="kpi-label">{kpi.label}</span>
              <span className="kpi-value">{kpi.value}</span>
              {kpi.sublabel && <span className="kpi-sublabel">{kpi.sublabel}</span>}
            </button>
          );
        })}
      </div>

      {selectedKpi && (
        <div className="kpi-inspector-bar">
          <div className="kpi-inspector-left">
            <Info size={14} />
            <span>
              <strong>{selectedKpi.label}:</strong> {selectedKpi.value}
              {selectedKpi.numeric_value !== null &&
                ` (raw: ${selectedKpi.numeric_value.toLocaleString()})`}
              {selectedKpi.sublabel ? ` — ${selectedKpi.sublabel}` : ""}
            </span>
          </div>
          <button
            type="button"
            className="mini-action-btn"
            onClick={() =>
              void copyText(
                `${selectedKpi.label}: ${selectedKpi.value}${
                  selectedKpi.sublabel ? ` (${selectedKpi.sublabel})` : ""
                }`
              )
            }
          >
            <Copy size={12} />
            Copy Metric
          </button>
        </div>
      )}
    </div>
  );
};
