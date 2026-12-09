"""Synthesizes grounded natural-language insights, KPI cards, and chart specs from query results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.schemas.analytics import ChartConfig, ChartSeries, KpiMetric


@dataclass(frozen=True)
class SynthesizedAnswer:
    """Grounded text answer, highlights, KPI cards, and chart configuration."""

    answer: str
    highlights: list[str]
    kpis: list[KpiMetric]
    chart: ChartConfig | None


def _fmt_currency(val: Any) -> str:
    try:
        return f"${float(val):,.2f}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_int(val: Any) -> str:
    try:
        return f"{int(round(float(val))):,}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_pct(val: Any) -> str:
    try:
        return f"{float(val):.2f}%"
    except (TypeError, ValueError):
        return str(val)


def _infer_format_type(col_name: str) -> str:
    lower = col_name.lower()
    if any(k in lower for k in ("pct", "rate", "percent", "share")):
        return "percentage"
    if any(k in lower for k in ("value", "amount", "income", "spend", "revenue")):
        return "currency"
    return "number"


def _humanize_col(col_name: str) -> str:
    return col_name.replace("_", " ").title()


def _format_metric(val: float, fmt_type: str) -> str:
    if fmt_type == "currency":
        return _fmt_currency(val)
    if fmt_type == "percentage":
        return _fmt_pct(val)
    return _fmt_int(val)


def _infer_generic_chart(columns: list[str], rows: list[dict[str, Any]], title: str) -> ChartConfig | None:
    if not rows or not columns:
        return None

    numeric_cols = [
        c
        for c in columns
        if any(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool) for r in rows)
    ]
    text_cols = [c for c in columns if c not in numeric_cols]

    if not numeric_cols or not text_cols:
        return None

    x_col = next((c for c in text_cols if "month" in c or "date" in c), text_cols[0])
    series_col = next(
        (c for c in text_cols if c != x_col and any(k in c for k in ("segment", "status", "type", "channel"))),
        None,
    )

    chart_type: str = "line" if ("month" in x_col or "date" in x_col) else "bar"

    y_series = [
        ChartSeries(key=c, label=_humanize_col(c), format_type=_infer_format_type(c))
        for c in numeric_cols[:3]
    ]
    return ChartConfig(
        chart_type=chart_type,  # type: ignore[arg-type]
        title=title,
        x_key=x_col,
        x_label=_humanize_col(x_col),
        series_key=series_col,
        y_series=y_series,
    )


def _build_generic_kpis(columns: list[str], rows: list[dict[str, Any]]) -> list[KpiMetric]:
    first = rows[0]
    numeric_cols = [
        c
        for c in columns
        if any(isinstance(r.get(c), (int, float)) and not isinstance(r.get(c), bool) for r in rows)
    ]
    text_cols = [c for c in columns if c not in numeric_cols]

    kpis: list[KpiMetric] = [
        KpiMetric(
            id="records_returned",
            label="Records Returned",
            value=_fmt_int(len(rows)),
            numeric_value=float(len(rows)),
            format_type="number",
            sublabel="Query result rows",
            tone="neutral",
        )
    ]

    if numeric_cols:
        primary_col = numeric_cols[0]
        fmt = _infer_format_type(primary_col)
        values = [float(r.get(primary_col) or 0) for r in rows]
        total_val = sum(values)
        max_val = max(values)
        avg_val = total_val / len(values)
        leader_label = str(first.get(text_cols[0], "Top Record")) if text_cols else "Leading Value"

        kpis.append(
            KpiMetric(
                id="leading_metric",
                label=f"Top {_humanize_col(primary_col)}",
                value=_format_metric(max_val, fmt),
                numeric_value=max_val,
                format_type=fmt,  # type: ignore[arg-type]
                sublabel=leader_label,
                tone="accent",
            )
        )
        if fmt != "percentage":
            kpis.append(
                KpiMetric(
                    id="total_metric",
                    label=f"Total {_humanize_col(primary_col)}",
                    value=_format_metric(total_val, fmt),
                    numeric_value=total_val,
                    format_type=fmt,  # type: ignore[arg-type]
                    sublabel=f"Across {len(rows)} rows",
                    tone="positive",
                )
            )
        kpis.append(
            KpiMetric(
                id="avg_metric",
                label=f"Average {_humanize_col(primary_col)}",
                value=_format_metric(avg_val, fmt),
                numeric_value=round(avg_val, 2),
                format_type=fmt,  # type: ignore[arg-type]
                sublabel="Mean per row",
                tone="neutral",
            )
        )

    return kpis[:4]


def synthesize_answer(
    question: str,
    intent: str,
    columns: list[str],
    rows: list[dict[str, Any]],
) -> SynthesizedAnswer:
    """Build a natural-language summary, KPI cards, and chart specification directly from DB rows."""
    if not rows:
        return SynthesizedAnswer(
            answer="No matching records were found in the database for your question.",
            highlights=["Try broadening your segment, branch, or time filters."],
            kpis=[
                KpiMetric(
                    id="records_returned",
                    label="Matching Records",
                    value="0",
                    numeric_value=0.0,
                    format_type="number",
                    sublabel="No data matched filters",
                    tone="warning",
                )
            ],
            chart=None,
        )

    if intent in {"monthly_onboarding_by_segment", "compare_segment_onboarding_monthly"}:
        count_key = "application_count" if "application_count" in rows[0] else "total_applications"
        total_apps = sum(int(r.get(count_key, 0) or 0) for r in rows)
        total_approved = sum(int(r.get("approved_count", r.get("approved_volume", 0)) or 0) for r in rows)
        approval_rate = (total_approved * 100.0 / total_apps) if total_apps else 0.0

        by_month: dict[str, int] = {}
        by_segment: dict[str, int] = {}
        for r in rows:
            m = str(r.get("month", ""))
            s = str(r.get("customer_segment", ""))
            cnt = int(r.get(count_key, 0) or 0)
            by_month[m] = by_month.get(m, 0) + cnt
            by_segment[s] = by_segment.get(s, 0) + cnt

        peak_month, peak_cnt = max(by_month.items(), key=lambda item: item[1])
        top_seg, top_seg_cnt = max(by_segment.items(), key=lambda item: item[1])
        seg_summary = ", ".join(f"{seg}: {_fmt_int(cnt)}" for seg, cnt in sorted(by_segment.items(), key=lambda x: -x[1]))

        answer = (
            f"Across {len(by_month)} months ({min(by_month)} to {max(by_month)}), there were "
            f"{_fmt_int(total_apps)} total onboarding applications ({seg_summary}). "
            f"Peak monthly volume occurred in {peak_month} with {_fmt_int(peak_cnt)} applications."
        )
        highlights = [
            f"Total applications analyzed: {_fmt_int(total_apps)} across {len(by_segment)} segments.",
            f"Highest volume month: {peak_month} ({_fmt_int(peak_cnt)} applications).",
            f"Segment totals — {seg_summary}.",
        ]
        kpis = [
            KpiMetric(
                id="total_applications",
                label="Total Applications",
                value=_fmt_int(total_apps),
                numeric_value=float(total_apps),
                format_type="number",
                sublabel=f"{min(by_month)} to {max(by_month)}",
                tone="accent",
            ),
            KpiMetric(
                id="peak_month",
                label="Peak Month Volume",
                value=_fmt_int(peak_cnt),
                numeric_value=float(peak_cnt),
                format_type="number",
                sublabel=f"Month: {peak_month}",
                tone="positive",
            ),
            KpiMetric(
                id="leading_segment",
                label=f"Top Segment ({top_seg})",
                value=_fmt_int(top_seg_cnt),
                numeric_value=float(top_seg_cnt),
                format_type="number",
                sublabel=f"{(top_seg_cnt * 100.0 / total_apps):.1f}% of applications" if total_apps else None,
                tone="neutral",
            ),
            KpiMetric(
                id="overall_approval_rate",
                label="Overall Approval Rate",
                value=_fmt_pct(approval_rate),
                numeric_value=round(approval_rate, 2),
                format_type="percentage",
                sublabel=f"{_fmt_int(total_approved)} approved",
                tone="positive" if approval_rate >= 60 else "warning",
            ),
        ]
        chart = ChartConfig(
            chart_type="line",
            title="Monthly Onboarding Applications by Customer Segment",
            x_key="month",
            x_label="Month",
            series_key="customer_segment",
            y_series=[ChartSeries(key=count_key, label="Applications", format_type="number")],
        )
        return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)

    if intent == "branch_rejection_rate":
        top = rows[0]
        non_zero = [r for r in rows if float(r.get("rejection_rate_pct") or 0) > 0]
        zero_branches = [r["branch_name"] for r in rows if float(r.get("rejection_rate_pct") or 0) == 0]
        total_apps = sum(int(r.get("total_applications") or 0) for r in rows)
        total_rej = sum(int(r.get("rejected_applications") or 0) for r in rows)
        avg_rej_rate = (total_rej * 100.0 / total_apps) if total_apps else 0.0

        answer = (
            f"{top['branch_name']} ({top['city']}) has the highest onboarding rejection rate at "
            f"{_fmt_pct(top.get('rejection_rate_pct', 0))} "
            f"({_fmt_int(top.get('rejected_applications', 0))} rejected out of {_fmt_int(top.get('total_applications', 0))} applications)."
        )
        if len(rows) > 1 and float(rows[1].get("rejection_rate_pct") or 0) > 0:
            second = rows[1]
            answer += (
                f" {second['branch_name']} follows at {_fmt_pct(second.get('rejection_rate_pct', 0))} "
                f"({_fmt_int(second.get('rejected_applications', 0))}/{_fmt_int(second.get('total_applications', 0))})."
            )
        highlights = [
            f"Highest rejection rate: {top['branch_name']} ({_fmt_pct(top.get('rejection_rate_pct', 0))}).",
            f"Branches with rejected applications: {len(non_zero)} of {len(rows)}.",
        ]
        if zero_branches:
            highlights.append(f"Zero-rejection branches: {', '.join(zero_branches)}.")

        kpis = [
            KpiMetric(
                id="highest_rejection_rate",
                label="Highest Rejection Rate",
                value=_fmt_pct(top.get("rejection_rate_pct", 0)),
                numeric_value=float(top.get("rejection_rate_pct") or 0),
                format_type="percentage",
                sublabel=f"{top['branch_name']} ({top['city']})",
                tone="warning",
            ),
            KpiMetric(
                id="network_rejection_rate",
                label="Network Rejection Rate",
                value=_fmt_pct(avg_rej_rate),
                numeric_value=round(avg_rej_rate, 2),
                format_type="percentage",
                sublabel=f"{_fmt_int(total_rej)} of {_fmt_int(total_apps)} apps",
                tone="neutral",
            ),
            KpiMetric(
                id="branches_with_rejections",
                label="Branches With Rejections",
                value=f"{len(non_zero)} / {len(rows)}",
                numeric_value=float(len(non_zero)),
                format_type="number",
                sublabel=f"{len(zero_branches)} zero-rejection branches",
                tone="accent",
            ),
            KpiMetric(
                id="total_rejected_apps",
                label="Total Rejected Applications",
                value=_fmt_int(total_rej),
                numeric_value=float(total_rej),
                format_type="number",
                sublabel="Across all evaluated branches",
                tone="warning",
            ),
        ]
        chart = ChartConfig(
            chart_type="bar",
            title="Onboarding Rejection Rate (%) by Branch",
            x_key="branch_name",
            x_label="Branch",
            y_series=[ChartSeries(key="rejection_rate_pct", label="Rejection Rate (%)", format_type="percentage")],
        )
        return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)

    if intent == "branch_approval_rate":
        top = rows[0]
        total_apps = sum(int(r.get("total_applications") or 0) for r in rows)
        total_app = sum(int(r.get("approved_applications") or 0) for r in rows)
        avg_rate = (total_app * 100.0 / total_apps) if total_apps else 0.0
        answer = (
            f"{top['branch_name']} ({top['city']}) leads in onboarding approval rate at "
            f"{_fmt_pct(top.get('approval_rate_pct', 0))} "
            f"({_fmt_int(top.get('approved_applications', 0))} approved out of {_fmt_int(top.get('total_applications', 0))} applications)."
        )
        highlights = [
            f"Top approving branch: {top['branch_name']} ({_fmt_pct(top.get('approval_rate_pct', 0))}).",
            f"Total branches evaluated: {len(rows)}.",
        ]
        kpis = [
            KpiMetric(
                id="top_approval_rate",
                label="Top Branch Approval Rate",
                value=_fmt_pct(top.get("approval_rate_pct", 0)),
                numeric_value=float(top.get("approval_rate_pct") or 0),
                format_type="percentage",
                sublabel=str(top["branch_name"]),
                tone="positive",
            ),
            KpiMetric(
                id="network_approval_rate",
                label="Network Approval Rate",
                value=_fmt_pct(avg_rate),
                numeric_value=round(avg_rate, 2),
                format_type="percentage",
                sublabel=f"{_fmt_int(total_app)} / {_fmt_int(total_apps)} approved",
                tone="accent",
            ),
            KpiMetric(
                id="branches_evaluated",
                label="Branches Evaluated",
                value=_fmt_int(len(rows)),
                numeric_value=float(len(rows)),
                format_type="number",
                sublabel="Active branch network",
                tone="neutral",
            ),
        ]
        chart = ChartConfig(
            chart_type="bar",
            title="Onboarding Approval Rate (%) by Branch",
            x_key="branch_name",
            x_label="Branch",
            y_series=[ChartSeries(key="approval_rate_pct", label="Approval Rate (%)", format_type="percentage")],
        )
        return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)

    if intent == "compare_retail_sme_onboarding":
        by_seg = {str(r["customer_segment"]): r for r in rows}
        retail = by_seg.get("Retail")
        sme = by_seg.get("SME")
        kpis: list[KpiMetric] = []
        if retail and sme:
            r_tot = int(retail.get("total_applications", 0) or 0)
            s_tot = int(sme.get("total_applications", 0) or 0)
            r_rate = float(retail.get("approval_rate_pct", 0) or 0)
            s_rate = float(sme.get("approval_rate_pct", 0) or 0)
            leader = "SME" if s_tot >= r_tot else "Retail"
            diff = abs(s_tot - r_tot)
            answer = (
                f"{leader} leads onboarding volume with {_fmt_int(max(r_tot, s_tot))} applications vs. "
                f"{_fmt_int(min(r_tot, s_tot))} ({diff} more). "
                f"Retail shows a {_fmt_pct(r_rate)} approval rate "
                f"({_fmt_int(retail.get('approved_volume', 0))} approved, {_fmt_int(retail.get('rejected_volume', 0))} rejected), "
                f"compared to SME's {_fmt_pct(s_rate)} approval rate "
                f"({_fmt_int(sme.get('approved_volume', 0))} approved, {_fmt_int(sme.get('rejected_volume', 0))} rejected)."
            )
            kpis = [
                KpiMetric(
                    id="retail_volume",
                    label="Retail Onboarding Volume",
                    value=_fmt_int(r_tot),
                    numeric_value=float(r_tot),
                    format_type="number",
                    sublabel=f"{_fmt_pct(r_rate)} approval rate",
                    tone="accent",
                ),
                KpiMetric(
                    id="sme_volume",
                    label="SME Onboarding Volume",
                    value=_fmt_int(s_tot),
                    numeric_value=float(s_tot),
                    format_type="number",
                    sublabel=f"{_fmt_pct(s_rate)} approval rate",
                    tone="accent",
                ),
                KpiMetric(
                    id="volume_leader",
                    label="Volume Leader",
                    value=leader,
                    numeric_value=float(max(r_tot, s_tot)),
                    format_type="text",
                    sublabel=f"+{diff} more applications",
                    tone="positive",
                ),
                KpiMetric(
                    id="approval_spread",
                    label="Approval Rate Spread",
                    value=_fmt_pct(abs(r_rate - s_rate)),
                    numeric_value=round(abs(r_rate - s_rate), 2),
                    format_type="percentage",
                    sublabel="Retail vs. SME difference",
                    tone="neutral",
                ),
            ]
        else:
            parts = [
                f"{r['customer_segment']}: {_fmt_int(r.get('total_applications', 0))} applications "
                f"({_fmt_pct(r.get('approval_rate_pct', 0))} approved)"
                for r in rows
            ]
            answer = "Segment onboarding volume comparison: " + "; ".join(parts) + "."
            kpis = _build_generic_kpis(columns, rows)

        highlights = [
            f"{r['customer_segment']}: {_fmt_int(r.get('total_applications', 0))} total "
            f"({_fmt_int(r.get('approved_volume', 0))} approved, {_fmt_int(r.get('rejected_volume', 0))} rejected, "
            f"{_fmt_pct(r.get('approval_rate_pct', 0))} approval rate)"
            for r in rows
        ]
        chart = ChartConfig(
            chart_type="bar",
            title="Retail vs. SME Onboarding Volumes",
            x_key="customer_segment",
            x_label="Customer Segment",
            y_series=[
                ChartSeries(key="approved_volume", label="Approved", format_type="number"),
                ChartSeries(key="rejected_volume", label="Rejected", format_type="number"),
                ChartSeries(key="in_progress_volume", label="Pending / Review", format_type="number"),
            ],
        )
        return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)

    if intent == "top_customers_by_transaction_value":
        leader = rows[0]
        combined_val = sum(float(r.get("total_transaction_value") or 0) for r in rows)
        total_tx = sum(int(r.get("transaction_count") or 0) for r in rows)
        avg_per_customer = combined_val / len(rows)

        answer = (
            f"The #1 customer by completed transaction value is {leader['customer_name']} "
            f"({leader['customer_segment']}, {leader['branch_name']}) with "
            f"{_fmt_currency(leader.get('total_transaction_value', 0))} across "
            f"{_fmt_int(leader.get('transaction_count', 0))} transactions. "
            f"Combined, these top {len(rows)} customers account for {_fmt_currency(combined_val)} in completed transaction volume."
        )
        highlights = [
            f"#{idx + 1} {r['customer_name']} ({r['customer_segment']}): {_fmt_currency(r.get('total_transaction_value', 0))} "
            f"across {_fmt_int(r.get('transaction_count', 0))} tx"
            for idx, r in enumerate(rows[:5])
        ]
        kpis = [
            KpiMetric(
                id="top_customer_value",
                label="#1 Customer Value",
                value=_fmt_currency(leader.get("total_transaction_value", 0)),
                numeric_value=float(leader.get("total_transaction_value") or 0),
                format_type="currency",
                sublabel=str(leader["customer_name"]),
                tone="positive",
            ),
            KpiMetric(
                id="combined_top_value",
                label=f"Top {len(rows)} Combined Value",
                value=_fmt_currency(combined_val),
                numeric_value=round(combined_val, 2),
                format_type="currency",
                sublabel=f"Across {_fmt_int(total_tx)} transactions",
                tone="accent",
            ),
            KpiMetric(
                id="avg_top_customer_value",
                label="Average Per Top Customer",
                value=_fmt_currency(avg_per_customer),
                numeric_value=round(avg_per_customer, 2),
                format_type="currency",
                sublabel=f"Top {len(rows)} mean value",
                tone="neutral",
            ),
            KpiMetric(
                id="top_tx_count",
                label="Completed Transactions",
                value=_fmt_int(total_tx),
                numeric_value=float(total_tx),
                format_type="number",
                sublabel=f"Among top {len(rows)} customers",
                tone="neutral",
            ),
        ]
        chart = ChartConfig(
            chart_type="bar",
            title=f"Top {len(rows)} Customers by Completed Transaction Value",
            x_key="customer_name",
            x_label="Customer",
            y_series=[
                ChartSeries(key="total_transaction_value", label="Total Transaction Value (USD)", format_type="currency")
            ],
        )
        return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)

    if intent == "monthly_transactions":
        total_val = sum(float(r.get("total_transaction_value") or 0) for r in rows)
        total_tx = sum(int(r.get("transaction_count") or 0) for r in rows)
        avg_month = total_val / len(rows)
        peak = max(rows, key=lambda r: float(r.get("total_transaction_value") or 0))
        answer = (
            f"Completed transaction volume across {len(rows)} months totals {_fmt_currency(total_val)}. "
            f"Peak monthly value occurred in {peak['month']} at {_fmt_currency(peak.get('total_transaction_value', 0))} "
            f"across {_fmt_int(peak.get('transaction_count', 0))} transactions."
        )
        highlights = [
            f"Total completed volume: {_fmt_currency(total_val)}.",
            f"Peak month: {peak['month']} ({_fmt_currency(peak.get('total_transaction_value', 0))}).",
        ]
        kpis = [
            KpiMetric(
                id="total_tx_value",
                label="Total Transaction Value",
                value=_fmt_currency(total_val),
                numeric_value=round(total_val, 2),
                format_type="currency",
                sublabel=f"Across {len(rows)} months",
                tone="positive",
            ),
            KpiMetric(
                id="peak_month_value",
                label="Peak Month Value",
                value=_fmt_currency(peak.get("total_transaction_value", 0)),
                numeric_value=float(peak.get("total_transaction_value") or 0),
                format_type="currency",
                sublabel=f"Month: {peak['month']}",
                tone="accent",
            ),
            KpiMetric(
                id="monthly_avg_value",
                label="Monthly Average Value",
                value=_fmt_currency(avg_month),
                numeric_value=round(avg_month, 2),
                format_type="currency",
                sublabel="Mean monthly throughput",
                tone="neutral",
            ),
            KpiMetric(
                id="total_tx_count",
                label="Completed Transactions",
                value=_fmt_int(total_tx),
                numeric_value=float(total_tx),
                format_type="number",
                sublabel="Total transaction count",
                tone="neutral",
            ),
        ]
        chart = ChartConfig(
            chart_type="line",
            title="Monthly Completed Transaction Value (USD)",
            x_key="month",
            x_label="Month",
            y_series=[
                ChartSeries(key="total_transaction_value", label="Total Value (USD)", format_type="currency")
            ],
        )
        return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)

    # Generic grounded synthesis for all other queries (including LLM-generated queries)
    first_row = rows[0]
    first_label_col = next((c for c in columns if isinstance(first_row.get(c), str)), columns[0])
    first_metric_col = next(
        (c for c in columns if isinstance(first_row.get(c), (int, float)) and not isinstance(first_row.get(c), bool)),
        None,
    )
    if first_metric_col:
        fmt_type = _infer_format_type(first_metric_col)
        top_val = float(first_row.get(first_metric_col) or 0)
        top_val_str = _format_metric(top_val, fmt_type)
        answer = (
            f"Returned {len(rows)} result(s) for '{question}'. "
            f"Leading entry: {first_row.get(first_label_col)} with {_humanize_col(first_metric_col)} of {top_val_str}."
        )
    else:
        answer = f"Returned {len(rows)} row(s) matching '{question}'."

    highlights = [
        f"Rows returned: {len(rows)} across {len(columns)} columns ({', '.join(columns[:4])}{'...' if len(columns) > 4 else ''})."
    ]
    kpis = _build_generic_kpis(columns, rows)
    chart = _infer_generic_chart(columns, rows, title=question.rstrip(".?"))
    return SynthesizedAnswer(answer=answer, highlights=highlights, kpis=kpis, chart=chart)
