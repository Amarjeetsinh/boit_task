import type { KpiMetric } from "../types/analytics";

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function slugifyFilename(name: string): string {
  return (
    name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 48) || "analytics-output"
  );
}

export function rowsToCsv(
  columns: string[],
  rows: Record<string, unknown>[]
): string {
  const escape = (val: unknown): string => {
    if (val === null || val === undefined) return "";
    const str = String(val);
    if (/[",\n\r]/.test(str)) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  };
  const header = columns.map(escape).join(",");
  const lines = rows.map((row) => columns.map((c) => escape(row[c])).join(","));
  return [header, ...lines].join("\n");
}

export function downloadCsv(
  columns: string[],
  rows: Record<string, unknown>[],
  filename: string
): void {
  const csv = rowsToCsv(columns, rows);
  triggerBlobDownload(new Blob([csv], { type: "text/csv;charset=utf-8" }), filename);
}

function serializeSvg(svgEl: SVGSVGElement): string {
  const clone = svgEl.cloneNode(true) as SVGSVGElement;
  const viewBox = svgEl.viewBox.baseVal;
  const width = viewBox && viewBox.width ? viewBox.width : svgEl.clientWidth || 720;
  const height = viewBox && viewBox.height ? viewBox.height : svgEl.clientHeight || 300;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(width));
  clone.setAttribute("height", String(height));

  // Inline background rectangle so exported SVG/PNG has a clean white/light canvas
  const bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  bg.setAttribute("x", "0");
  bg.setAttribute("y", "0");
  bg.setAttribute("width", String(width));
  bg.setAttribute("height", String(height));
  bg.setAttribute("fill", "#ffffff");
  clone.insertBefore(bg, clone.firstChild);

  return new XMLSerializer().serializeToString(clone);
}

export function downloadSvgElement(svgEl: SVGSVGElement, filename: string): void {
  const svgMarkup = serializeSvg(svgEl);
  triggerBlobDownload(
    new Blob([svgMarkup], { type: "image/svg+xml;charset=utf-8" }),
    filename
  );
}

export async function svgElementToPngBlob(
  svgEl: SVGSVGElement,
  title?: string
): Promise<Blob> {
  const svgMarkup = serializeSvg(svgEl);
  const svgBlob = new Blob([svgMarkup], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(svgBlob);

  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("Failed to render SVG to image."));
      image.src = url;
    });

    const scale = 2;
    const headerH = title ? 44 : 0;
    const width = img.width || 720;
    const height = (img.height || 300) + headerH;

    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas context unavailable.");

    ctx.scale(scale, scale);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);

    if (title) {
      ctx.fillStyle = "#0f172a";
      ctx.font = "700 15px Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
      ctx.fillText(title, 20, 28);
    }

    ctx.drawImage(img, 0, headerH, width, height - headerH);

    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob);
        else reject(new Error("Failed to encode PNG."));
      }, "image/png");
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function downloadSvgAsPng(
  svgEl: SVGSVGElement,
  filename: string,
  title?: string
): Promise<void> {
  const blob = await svgElementToPngBlob(svgEl, title);
  triggerBlobDownload(blob, filename);
}

export async function copySvgAsPngOrMarkup(
  svgEl: SVGSVGElement,
  title?: string
): Promise<"image" | "svg" | "failed"> {
  try {
    if (typeof ClipboardItem !== "undefined" && navigator.clipboard?.write) {
      const blob = await svgElementToPngBlob(svgEl, title);
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      return "image";
    }
  } catch {
    // Fallback to SVG text copy below
  }

  const ok = await copyText(serializeSvg(svgEl));
  return ok ? "svg" : "failed";
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
): void {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

const TONE_ACCENTS: Record<KpiMetric["tone"], { bar: string; bg: string }> = {
  accent: { bar: "#2563eb", bg: "#eff6ff" },
  positive: { bar: "#059669", bg: "#ecfdf5" },
  warning: { bar: "#d97706", bg: "#fffbeb" },
  neutral: { bar: "#475569", bg: "#f8fafc" },
};

export async function kpiCardsToPngBlob(
  kpis: KpiMetric[],
  title: string
): Promise<Blob> {
  const cols = Math.min(kpis.length, 4) || 1;
  const rowsCount = Math.ceil(kpis.length / cols);
  const pad = 24;
  const gap = 16;
  const cardW = 220;
  const cardH = 112;
  const headerH = 42;

  const width = pad * 2 + cols * cardW + (cols - 1) * gap;
  const height = pad * 2 + headerH + rowsCount * cardH + (rowsCount - 1) * gap;
  const scale = 2;

  const canvas = document.createElement("canvas");
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas context unavailable.");

  ctx.scale(scale, scale);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = "#0f172a";
  ctx.font = "700 15px Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
  ctx.fillText(title, pad, pad + 18);

  kpis.forEach((kpi, idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    const x = pad + col * (cardW + gap);
    const y = pad + headerH + row * (cardH + gap);
    const palette = TONE_ACCENTS[kpi.tone] ?? TONE_ACCENTS.neutral;

    drawRoundedRect(ctx, x, y, cardW, cardH, 10);
    ctx.fillStyle = palette.bg;
    ctx.fill();
    ctx.lineWidth = 1;
    ctx.strokeStyle = "#cbd5e1";
    ctx.stroke();

    drawRoundedRect(ctx, x, y, 5, cardH, 3);
    ctx.fillStyle = palette.bar;
    ctx.fill();

    ctx.fillStyle = "#475569";
    ctx.font = "600 11px Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
    ctx.fillText(kpi.label.toUpperCase().slice(0, 28), x + 16, y + 26);

    ctx.fillStyle = "#0f172a";
    ctx.font = "700 22px Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
    ctx.fillText(kpi.value.slice(0, 18), x + 16, y + 62);

    if (kpi.sublabel) {
      ctx.fillStyle = "#64748b";
      ctx.font = "500 11.5px Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif";
      ctx.fillText(kpi.sublabel.slice(0, 30), x + 16, y + 90);
    }
  });

  return await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("Failed to export KPI cards PNG."));
    }, "image/png");
  });
}

export async function downloadKpiCardsPng(
  kpis: KpiMetric[],
  title: string,
  filename: string
): Promise<void> {
  const blob = await kpiCardsToPngBlob(kpis, title);
  triggerBlobDownload(blob, filename);
}
