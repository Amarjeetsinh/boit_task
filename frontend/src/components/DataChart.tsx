import React, { useMemo, useRef, useState } from "react";
import { BarChart3, Check, Copy, Download, LineChart as LineIcon } from "lucide-react";
import type { ChartConfig, ChartSeries } from "../types/analytics";
import {
  copySvgAsPngOrMarkup,
  downloadSvgAsPng,
  downloadSvgElement,
  slugifyFilename,
} from "../utils/exportUtils";

interface DataChartProps {
  chart: ChartConfig;
  rows: Record<string, unknown>[];
}

const PALETTE = [
  "#2563eb", // cobalt
  "#059669", // emerald
  "#d97706", // amber
  "#7c3aed", // violet
  "#db2777", // rose
  "#0891b2", // cyan
];

function formatValue(val: number, formatType: ChartSeries["format_type"]): string {
  if (!Number.isFinite(val)) return "0";
  if (formatType === "currency") {
    if (Math.abs(val) >= 1_000_000) return `$${(val / 1_000_000).toFixed(2)}M`;
    if (Math.abs(val) >= 1_000) return `$${(val / 1_000).toFixed(1)}K`;
    return `$${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  }
  if (formatType === "percentage") {
    return `${val.toFixed(1)}%`;
  }
  return val.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function formatFullValue(val: number, formatType: ChartSeries["format_type"]): string {
  if (!Number.isFinite(val)) return "0";
  if (formatType === "currency") {
    return `$${val.toLocaleString(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  }
  if (formatType === "percentage") {
    return `${val.toFixed(2)}%`;
  }
  return val.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function truncateLabel(label: string, maxLen = 16): string {
  return label.length > maxLen ? `${label.slice(0, maxLen - 1)}…` : label;
}

export const DataChart: React.FC<DataChartProps> = ({ chart, rows }) => {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [mode, setMode] = useState<"bar" | "line">(
    chart.chart_type === "line" ? "line" : "bar"
  );
  const [hiddenSeries, setHiddenSeries] = useState<Record<string, boolean>>({});
  const [hovered, setHovered] = useState<{
    catIdx: number;
    title: string;
    detail: string;
  } | null>(null);
  const [pinned, setPinned] = useState<{
    catIdx: number;
    title: string;
    detail: string;
  } | null>(null);
  const [copiedMsg, setCopiedMsg] = useState<string | null>(null);

  const prepared = useMemo(() => {
    if (!rows.length || !chart.y_series.length) {
      return null;
    }

    if (chart.series_key) {
      const metric = chart.y_series[0];
      const categories: string[] = [];
      const seriesNames: string[] = [];
      const matrix: Record<string, Record<string, number>> = {};

      for (const row of rows) {
        const xVal = String(row[chart.x_key] ?? "");
        const sVal = String(row[chart.series_key] ?? "Other");
        const yVal = Number(row[metric.key] ?? 0);
        if (!categories.includes(xVal)) categories.push(xVal);
        if (!seriesNames.includes(sVal)) seriesNames.push(sVal);
        if (!matrix[xVal]) matrix[xVal] = {};
        matrix[xVal][sVal] =
          (matrix[xVal][sVal] ?? 0) + (Number.isFinite(yVal) ? yVal : 0);
      }

      const seriesDefs: ChartSeries[] = seriesNames.map((s) => ({
        key: s,
        label: s,
        format_type: metric.format_type,
      }));

      const dataPoints = categories.map((cat) => ({
        label: cat,
        values: seriesDefs.map((sd) => matrix[cat]?.[sd.key] ?? 0),
      }));

      return { dataPoints, seriesDefs };
    }

    const seriesDefs = chart.y_series;
    const dataPoints = rows.slice(0, 24).map((row) => ({
      label: String(row[chart.x_key] ?? ""),
      values: seriesDefs.map((s) => {
        const n = Number(row[s.key] ?? 0);
        return Number.isFinite(n) ? n : 0;
      }),
    }));

    return { dataPoints, seriesDefs };
  }, [chart, rows]);

  if (!prepared || !prepared.dataPoints.length) {
    return null;
  }

  const { dataPoints, seriesDefs } = prepared;
  const visibleSeriesWithIdx = seriesDefs
    .map((s, idx) => ({ series: s, color: PALETTE[idx % PALETTE.length], origIdx: idx }))
    .filter((entry) => !hiddenSeries[entry.series.key]);

  const activeSeriesList =
    visibleSeriesWithIdx.length > 0
      ? visibleSeriesWithIdx
      : [{ series: seriesDefs[0], color: PALETTE[0], origIdx: 0 }];

  const primaryFormat = activeSeriesList[0]?.series.format_type ?? "number";

  const width = 700;
  const height = 280;
  const padLeft = 74;
  const padRight = 26;
  const padTop = 24;
  const padBottom = 58;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const visibleVals = dataPoints.flatMap((dp) =>
    activeSeriesList.map((s) => dp.values[s.origIdx] ?? 0)
  );
  const rawMax = Math.max(...visibleVals, 1);
  const yMax = rawMax <= 10 ? Math.ceil(rawMax) : rawMax * 1.12;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const activeNotice = hovered ?? pinned;

  const toggleSeries = (key: string) => {
    setHiddenSeries((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      const remaining = seriesDefs.filter((s) => !next[s.key]);
      if (remaining.length === 0) return prev;
      return next;
    });
  };

  const handleCopyChart = async () => {
    if (!svgRef.current) return;
    const outcome = await copySvgAsPngOrMarkup(svgRef.current, chart.title);
    setCopiedMsg(
      outcome === "image" ? "Copied PNG" : outcome === "svg" ? "Copied SVG" : "Copy Failed"
    );
    setTimeout(() => setCopiedMsg(null), 1800);
  };

  const handleDownloadPng = async () => {
    if (!svgRef.current) return;
    try {
      const base = slugifyFilename(chart.title);
      await downloadSvgAsPng(svgRef.current, `${base}-${mode}-chart.png`, chart.title);
    } catch {
      setCopiedMsg("Export Failed");
      setTimeout(() => setCopiedMsg(null), 1800);
    }
  };

  const handleDownloadSvg = () => {
    if (!svgRef.current) return;
    const base = slugifyFilename(chart.title);
    downloadSvgElement(svgRef.current, `${base}-${mode}-chart.svg`);
  };

  return (
    <div className="chart-card">
      <div className="chart-header">
        <div className="chart-title-group">
          <h4>{chart.title}</h4>
          <div className="chart-mode-toggle" role="group" aria-label="Chart Type">
            <button
              type="button"
              className={mode === "bar" ? "mode-pill active" : "mode-pill"}
              onClick={() => setMode("bar")}
            >
              <BarChart3 size={12} /> Bar
            </button>
            <button
              type="button"
              className={mode === "line" ? "mode-pill active" : "mode-pill"}
              onClick={() => setMode("line")}
            >
              <LineIcon size={12} /> Line
            </button>
          </div>
        </div>

        <div className="export-btn-group">
          <button
            type="button"
            className="mini-action-btn"
            onClick={() => void handleCopyChart()}
          >
            {copiedMsg ? <Check size={12} /> : <Copy size={12} />}
            {copiedMsg ?? "Copy Chart"}
          </button>
          <button
            type="button"
            className="mini-action-btn"
            onClick={() => void handleDownloadPng()}
          >
            <Download size={12} />
            PNG
          </button>
          <button type="button" className="mini-action-btn" onClick={handleDownloadSvg}>
            <Download size={12} />
            SVG
          </button>
        </div>
      </div>

      {/* Interactive Legend + Active Value Banner */}
      <div className="chart-subbar">
        <div className="chart-legend-inline">
          {seriesDefs.map((s, idx) => {
            const isHidden = Boolean(hiddenSeries[s.key]);
            const color = PALETTE[idx % PALETTE.length];
            return (
              <button
                key={s.key}
                type="button"
                className={`legend-toggle-btn ${isHidden ? "muted" : ""}`}
                onClick={() => toggleSeries(s.key)}
                title="Click to toggle series visibility"
              >
                <span
                  className="legend-dot"
                  style={{ backgroundColor: isHidden ? "#cbd5e1" : color }}
                />
                {s.label}
              </button>
            );
          })}
        </div>

        {activeNotice ? (
          <span className="chart-hover-pill">
            {activeNotice.title}: <strong>{activeNotice.detail}</strong>
            {pinned && !hovered ? " (pinned — click again to clear)" : ""}
          </span>
        ) : (
          <span className="chart-hint-text">Hover or click data points to inspect</span>
        )}
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${width} ${height}`}
        className="cartesian-svg"
        role="img"
        aria-label={chart.title}
      >
        {/* Horizontal gridlines */}
        {ticks.map((t) => {
          const y = padTop + plotH - t * plotH;
          const val = yMax * t;
          return (
            <g key={t}>
              <line
                x1={padLeft}
                y1={y}
                x2={width - padRight}
                y2={y}
                stroke="#e2e8f0"
                strokeDasharray={t === 0 ? undefined : "3 3"}
              />
              <text x={padLeft - 8} y={y + 4} textAnchor="end" className="axis-tick-text">
                {formatValue(val, primaryFormat)}
              </text>
            </g>
          );
        })}

        {mode === "line" ? (
          <>
            {/* Vertical crosshair guide when hovering/pinned */}
            {activeNotice && (
              <line
                x1={
                  dataPoints.length > 1
                    ? padLeft + activeNotice.catIdx * (plotW / (dataPoints.length - 1))
                    : padLeft + plotW / 2
                }
                y1={padTop}
                x2={
                  dataPoints.length > 1
                    ? padLeft + activeNotice.catIdx * (plotW / (dataPoints.length - 1))
                    : padLeft + plotW / 2
                }
                y2={padTop + plotH}
                stroke="#94a3b8"
                strokeDasharray="4 4"
              />
            )}

            {activeSeriesList.map(({ series, color, origIdx }) => {
              const step =
                dataPoints.length > 1 ? plotW / (dataPoints.length - 1) : plotW / 2;
              const pts = dataPoints.map((dp, i) => {
                const x = dataPoints.length > 1 ? padLeft + i * step : padLeft + plotW / 2;
                const val = dp.values[origIdx] ?? 0;
                const y = padTop + plotH - (val / yMax) * plotH;
                return { x, y, label: dp.label, val, catIdx: i };
              });
              const polyline = pts.map((p) => `${p.x},${p.y}`).join(" ");
              const area =
                activeSeriesList.length === 1 && pts.length > 1
                  ? `${pts[0].x},${padTop + plotH} ${polyline} ${pts[pts.length - 1].x},${padTop + plotH}`
                  : "";

              return (
                <g key={series.key}>
                  {area && <polygon points={area} fill={color} fillOpacity={0.12} />}
                  <polyline
                    fill="none"
                    stroke={color}
                    strokeWidth={2.6}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    points={polyline}
                  />
                  {pts.map((p) => {
                    const isActive =
                      activeNotice?.catIdx === p.catIdx &&
                      activeNotice?.title.includes(series.label);
                    const info = {
                      catIdx: p.catIdx,
                      title: `${p.label} · ${series.label}`,
                      detail: formatFullValue(p.val, series.format_type),
                    };
                    return (
                      <g key={`${series.key}-${p.label}`}>
                        <circle
                          cx={p.x}
                          cy={p.y}
                          r={isActive ? 6.5 : 4.5}
                          fill={isActive ? color : "#ffffff"}
                          stroke={color}
                          strokeWidth={2.5}
                          className="chart-interactive"
                          onMouseEnter={() => setHovered(info)}
                          onMouseLeave={() => setHovered(null)}
                          onClick={() =>
                            setPinned((prev) =>
                              prev && prev.title === info.title ? null : info
                            )
                          }
                        />
                        {dataPoints.length <= 8 && activeSeriesList.length === 1 && (
                          <text
                            x={p.x}
                            y={p.y - 10}
                            textAnchor="middle"
                            className="bar-top-value"
                          >
                            {formatValue(p.val, series.format_type)}
                          </text>
                        )}
                      </g>
                    );
                  })}
                </g>
              );
            })}

            {dataPoints.map((dp, i) => {
              const step =
                dataPoints.length > 1 ? plotW / (dataPoints.length - 1) : plotW / 2;
              const x = dataPoints.length > 1 ? padLeft + i * step : padLeft + plotW / 2;
              return (
                <text
                  key={dp.label}
                  x={x}
                  y={height - 20}
                  textAnchor="middle"
                  className="axis-label-text"
                >
                  {truncateLabel(dp.label, dataPoints.length > 7 ? 11 : 16)}
                </text>
              );
            })}
          </>
        ) : (
          dataPoints.map((dp, catIdx) => {
            const groupW = plotW / dataPoints.length;
            const innerGroupW = Math.min(groupW * 0.74, 86);
            const barW = Math.max(
              8,
              (innerGroupW - (activeSeriesList.length - 1) * 4) / activeSeriesList.length
            );
            const groupStartX = padLeft + catIdx * groupW + (groupW - innerGroupW) / 2;
            const centerX = padLeft + catIdx * groupW + groupW / 2;

            return (
              <g key={dp.label}>
                {activeSeriesList.map(({ series, color, origIdx }, visIdx) => {
                  const val = dp.values[origIdx] ?? 0;
                  const barH = Math.max(2, (val / yMax) * plotH);
                  const x = groupStartX + visIdx * (barW + 4);
                  const y = padTop + plotH - barH;
                  const info = {
                    catIdx,
                    title: `${dp.label} · ${series.label}`,
                    detail: formatFullValue(val, series.format_type),
                  };
                  const isPinnedBar = pinned?.title === info.title;

                  return (
                    <g key={`${dp.label}-${series.key}`}>
                      <rect
                        x={x}
                        y={y}
                        width={barW}
                        height={barH}
                        rx={3}
                        fill={color}
                        stroke={isPinnedBar ? "#0f172a" : "none"}
                        strokeWidth={isPinnedBar ? 2 : 0}
                        className="chart-interactive"
                        onMouseEnter={() => setHovered(info)}
                        onMouseLeave={() => setHovered(null)}
                        onClick={() =>
                          setPinned((prev) =>
                            prev && prev.title === info.title ? null : info
                          )
                        }
                      />
                      {dataPoints.length <= 8 && activeSeriesList.length === 1 && (
                        <text
                          x={x + barW / 2}
                          y={y - 5}
                          textAnchor="middle"
                          className="bar-top-value"
                        >
                          {formatValue(val, series.format_type)}
                        </text>
                      )}
                    </g>
                  );
                })}
                <text
                  x={centerX}
                  y={height - 22}
                  textAnchor="middle"
                  className="axis-label-text"
                >
                  {truncateLabel(dp.label, dataPoints.length > 6 ? 12 : 18)}
                </text>
              </g>
            );
          })
        )}
      </svg>
    </div>
  );
};
