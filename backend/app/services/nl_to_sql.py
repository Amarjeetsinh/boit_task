"""Hybrid Natural-Language to MySQL query planner (optional LLM + deterministic semantic engine)."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal

import httpx

from app.config import Settings, get_settings
from app.schemas.analytics import ConversationMessage

SCHEMA_PROMPT = """You are a senior banking data analyst writing MySQL 8.0 read-only SELECT queries.
Available database: conversational_analyst
Available tables and columns:
1. branch (branch_id PK, branch_code, branch_name, city, region, country, manager_name, opened_date, is_active)
2. customer_information (customer_id PK, branch_id FK->branch.branch_id, customer_code, customer_name,
   customer_segment ENUM('Retail','SME','Corporate'),
   onboarding_status ENUM('Approved','Rejected','Pending','Under Review'),
   application_date DATE, onboarding_date DATE, rejection_reason,
   risk_rating ENUM('Low','Medium','High'), kyc_verified BOOLEAN, monthly_income_usd DECIMAL, email, phone)
3. customer_onboarding (onboarding_id PK, customer_id FK->customer_information.customer_id,
   branch_id FK->branch.branch_id, application_code,
   customer_segment ENUM('Retail','SME','Corporate'),
   onboarding_status ENUM('Approved','Rejected','Pending','Under Review'),
   onboarding_channel ENUM('Branch','Digital','Partner','Relationship Manager'),
   kyc_stage ENUM('Submitted','KYC Verified','Compliance Review','Completed','Declined'),
   application_date DATE, decision_date DATE, processing_days INT, rejection_reason, assigned_officer)
4. `transaction` (transaction_id PK, customer_id FK->customer_information.customer_id, branch_id FK->branch.branch_id,
   reference_code, transaction_date DATETIME,
   transaction_type ENUM('Deposit','Withdrawal','Transfer','Payment','Loan Disbursement','FX'),
   amount DECIMAL, currency, channel ENUM('Mobile','Web','Branch','ATM'),
   status ENUM('Completed','Pending','Failed','Reversed'), description)

Rules:
- Determine which table(s) among branch, customer_information, customer_onboarding, and `transaction` are relevant to the question.
- Return ONLY a single valid MySQL SELECT or WITH ... SELECT query (no markdown, no explanation, no comments, no semicolon).
- Always backtick-quote `transaction`.
- Never access system schemas or modify data.
- The dataset spans June 2026 through December 2026; do NOT filter by CURDATE() or NOW() unless explicitly requested.
- Default to status = 'Completed' when computing customer/branch transaction value unless asked for all/failed/pending statuses.
"""

_NUMBER_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "fifteen": 15,
    "twenty": 20,
}


class InvalidQuestionError(Exception):
    """Raised when a question is off-topic or cannot be mapped to the business domain."""

    def __init__(self, message: str, suggestions: list[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.suggestions = suggestions or [
            "Show monthly onboarding applications by customer segment.",
            "Which branches have the highest rejection rate?",
            "Compare retail and SME onboarding volumes.",
            "Show the top five customers by transaction value.",
        ]


_DOMAIN_KEYWORDS: tuple[str, ...] = (
    "branch",
    "branches",
    "customer",
    "customers",
    "client",
    "clients",
    "transaction",
    "transactions",
    "tx",
    "onboarding",
    "onboard",
    "application",
    "applications",
    "applicant",
    "segment",
    "segments",
    "retail",
    "sme",
    "corporate",
    "rejection",
    "reject",
    "rejected",
    "approval",
    "approve",
    "approved",
    "pending",
    "review",
    "volume",
    "volumes",
    "value",
    "amount",
    "spend",
    "income",
    "kyc",
    "risk",
    "channel",
    "mobile",
    "web",
    "atm",
    "deposit",
    "withdrawal",
    "transfer",
    "payment",
    "loan",
    "fx",
    "overview",
    "summary",
    "report",
    "metrics",
    "kpi",
    "region",
    "city",
    "turnaround",
    "processing",
    "officer",
    "stage",
)


@dataclass(frozen=True)
class PlannedQuery:
    """Generated SQL query plus semantic intent metadata."""

    intent: str
    sql: str
    engine_used: Literal["semantic_planner", "openai", "gemini"]
    follow_ups: list[str]


def _extract_limit(text: str, default: int = 5, max_cap: int = 50) -> int:
    digit_match = re.search(r"\b(?:top|bottom|first|last)\s+(\d+)\b", text, re.IGNORECASE)
    if digit_match:
        return max(1, min(int(digit_match.group(1)), max_cap))

    for word, val in _NUMBER_WORDS.items():
        if re.search(rf"\b(?:top|bottom|first|last)\s+{word}\b", text, re.IGNORECASE):
            return max(1, min(val, max_cap))
    return default


def _detect_segment_filter(text: str) -> str | None:
    lower = text.lower()
    has_retail = "retail" in lower
    has_sme = "sme" in lower or "small business" in lower
    has_corp = "corporate" in lower or "enterprise" in lower
    selected = []
    if has_retail:
        selected.append("'Retail'")
    if has_sme:
        selected.append("'SME'")
    if has_corp:
        selected.append("'Corporate'")
    if 0 < len(selected) < 3:
        return ", ".join(selected)
    return None


def _plan_deterministic(
    question: str,
    history: list[ConversationMessage] | None = None,
) -> PlannedQuery:
    """Deterministic semantic SQL planner covering banking onboarding, branch, and transaction analytics."""
    q = question.lower().strip()

    # Check if user asks a short follow-up referencing prior topic
    if history and len(q.split()) <= 5 and any(
        kw in q for kw in ("what about", "show monthly", "by month", "lowest", "top 10", "corporate")
    ):
        last_user = next((m.content.lower() for m in reversed(history) if m.role == "user"), "")
        if last_user and last_user != q:
            q = f"{last_user} {q}"

    has_monthly = any(w in q for w in ("monthly", "by month", "per month", "each month", "month over month", "trend"))
    has_onboarding = any(w in q for w in ("onboarding", "onboard", "application", "applications", "applicant", "signup"))
    has_segment = any(w in q for w in ("segment", "retail", "sme", "corporate"))
    has_branch = any(w in q for w in ("branch", "branches", "office", "location", "region"))
    has_rejection = any(w in q for w in ("reject", "rejection", "rejected", "decline", "declined"))
    has_approval = any(w in q for w in ("approve", "approval", "approved"))
    has_reason = any(w in q for w in ("reason", "reasons", "why"))
    has_compare = any(w in q for w in ("compare", "comparison", "versus", "vs", "difference", "between"))
    has_customer = any(w in q for w in ("customer", "customers", "client", "clients", "account"))
    has_tx = any(w in q for w in ("transaction", "transactions", "tx", "value", "spend", "spending", "volume", "amount", "payment", "deposit"))
    has_channel = "channel" in q or any(w in q for w in ("mobile", "web", "atm"))
    has_tx_type = any(w in q for w in ("transaction type", "type of transaction", "by type", "deposit", "withdrawal", "fx", "loan"))
    has_risk = "risk" in q

    # 1. Rejection reasons breakdown
    if has_rejection and has_reason:
        return PlannedQuery(
            intent="rejection_reasons",
            engine_used="semantic_planner",
            sql="""
            SELECT
                COALESCE(rejection_reason, 'Unspecified') AS rejection_reason,
                COUNT(*) AS rejected_count,
                ROUND(
                    COUNT(*) * 100.0 / NULLIF((SELECT COUNT(*) FROM customer_onboarding WHERE onboarding_status = 'Rejected'), 0),
                    2
                ) AS share_pct
            FROM customer_onboarding
            WHERE onboarding_status = 'Rejected'
            GROUP BY COALESCE(rejection_reason, 'Unspecified')
            ORDER BY rejected_count DESC
            """.strip(),
            follow_ups=[
                "Which branches have the highest rejection rate?",
                "Compare retail and SME onboarding volumes.",
                "Show monthly onboarding applications by customer segment.",
            ],
        )

    # 2. Branch rejection / approval rate
    if has_branch and (has_rejection or has_approval):
        order_dir = "ASC" if any(w in q for w in ("lowest", "least", "best", "smallest")) and has_rejection else "DESC"
        if has_approval and not has_rejection:
            return PlannedQuery(
                intent="branch_approval_rate",
                engine_used="semantic_planner",
                sql=f"""
                SELECT
                    b.branch_code,
                    b.branch_name,
                    b.city,
                    b.region,
                    COUNT(o.onboarding_id) AS total_applications,
                    SUM(CASE WHEN o.onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_applications,
                    SUM(CASE WHEN o.onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_applications,
                    COALESCE(
                        ROUND(
                            SUM(CASE WHEN o.onboarding_status = 'Approved' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(o.onboarding_id), 0),
                            2
                        ),
                        0.00
                    ) AS approval_rate_pct
                FROM branch b
                LEFT JOIN customer_onboarding o ON b.branch_id = o.branch_id
                GROUP BY b.branch_id, b.branch_code, b.branch_name, b.city, b.region
                ORDER BY approval_rate_pct {order_dir}, approved_applications DESC
                """.strip(),
                follow_ups=[
                    "Which branches have the highest rejection rate?",
                    "What are the top rejection reasons?",
                    "Show transaction volume by branch.",
                ],
            )
        return PlannedQuery(
            intent="branch_rejection_rate",
            engine_used="semantic_planner",
            sql=f"""
            SELECT
                b.branch_code,
                b.branch_name,
                b.city,
                b.region,
                COUNT(o.onboarding_id) AS total_applications,
                SUM(CASE WHEN o.onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_applications,
                SUM(CASE WHEN o.onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_applications,
                COALESCE(
                    ROUND(
                        SUM(CASE WHEN o.onboarding_status = 'Rejected' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(o.onboarding_id), 0),
                        2
                    ),
                    0.00
                ) AS rejection_rate_pct
            FROM branch b
            LEFT JOIN customer_onboarding o ON b.branch_id = o.branch_id
            GROUP BY b.branch_id, b.branch_code, b.branch_name, b.city, b.region
            ORDER BY rejection_rate_pct {order_dir}, rejected_applications DESC
            """.strip(),
            follow_ups=[
                "What are the most common rejection reasons?",
                "Show monthly onboarding applications by customer segment.",
                "Show the top five customers by transaction value.",
            ],
        )

    # 3. Compare Retail and SME (or segments) onboarding volumes
    if (has_compare and has_segment) or (
        ("retail" in q and "sme" in q) and (has_onboarding or "volume" in q or "volumes" in q)
    ):
        segment_in = _detect_segment_filter(q) or "'Retail', 'SME'"
        if has_monthly:
            return PlannedQuery(
                intent="compare_segment_onboarding_monthly",
                engine_used="semantic_planner",
                sql=f"""
                SELECT
                    DATE_FORMAT(application_date, '%Y-%m') AS month,
                    customer_segment,
                    COUNT(*) AS total_applications,
                    SUM(CASE WHEN onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_volume,
                    SUM(CASE WHEN onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_volume
                FROM customer_onboarding
                WHERE customer_segment IN ({segment_in})
                GROUP BY DATE_FORMAT(application_date, '%Y-%m'), customer_segment
                ORDER BY month ASC, customer_segment ASC
                """.strip(),
                follow_ups=[
                    "Compare retail and SME onboarding volumes.",
                    "Which branches have the highest rejection rate?",
                    "Show the top five customers by transaction value.",
                ],
            )
        return PlannedQuery(
            intent="compare_retail_sme_onboarding",
            engine_used="semantic_planner",
            sql=f"""
            SELECT
                customer_segment,
                COUNT(*) AS total_applications,
                SUM(CASE WHEN onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_volume,
                SUM(CASE WHEN onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_volume,
                SUM(CASE WHEN onboarding_status IN ('Pending', 'Under Review') THEN 1 ELSE 0 END) AS in_progress_volume,
                ROUND(
                    SUM(CASE WHEN onboarding_status = 'Approved' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0),
                    2
                ) AS approval_rate_pct
            FROM customer_onboarding
            WHERE customer_segment IN ({segment_in})
            GROUP BY customer_segment
            ORDER BY total_applications DESC
            """.strip(),
            follow_ups=[
                "Show monthly onboarding applications by customer segment.",
                "Which branches have the highest rejection rate?",
                "Show transaction value by customer segment.",
            ],
        )

    # 4. Monthly onboarding applications by customer segment
    if (has_monthly and has_onboarding) or (has_onboarding and has_segment and not has_branch):
        seg_filter = _detect_segment_filter(q)
        where_clause = f"WHERE customer_segment IN ({seg_filter})" if seg_filter else ""
        if has_monthly or ("segment" in q and not has_compare):
            return PlannedQuery(
                intent="monthly_onboarding_by_segment",
                engine_used="semantic_planner",
                sql=f"""
                SELECT
                    DATE_FORMAT(application_date, '%Y-%m') AS month,
                    customer_segment,
                    COUNT(*) AS application_count,
                    SUM(CASE WHEN onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_count,
                    SUM(CASE WHEN onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_count
                FROM customer_onboarding
                {where_clause}
                GROUP BY DATE_FORMAT(application_date, '%Y-%m'), customer_segment
                ORDER BY month ASC, customer_segment ASC
                """.strip(),
                follow_ups=[
                    "Compare retail and SME onboarding volumes.",
                    "Which branches have the highest rejection rate?",
                    "Show the top five customers by transaction value.",
                ],
            )

    # 5. Top N customers by transaction value
    if has_customer and (has_tx or any(w in q for w in ("top", "highest", "largest", "biggest", "rank"))):
        limit_n = _extract_limit(q, default=5, max_cap=50)
        seg_filter = _detect_segment_filter(q)
        seg_clause = f"AND c.customer_segment IN ({seg_filter})" if seg_filter else ""
        order_dir = "ASC" if any(w in q for w in ("lowest", "bottom", "smallest")) else "DESC"
        return PlannedQuery(
            intent="top_customers_by_transaction_value",
            engine_used="semantic_planner",
            sql=f"""
            SELECT
                c.customer_code,
                c.customer_name,
                c.customer_segment,
                b.branch_name,
                COUNT(t.transaction_id) AS transaction_count,
                ROUND(SUM(t.amount), 2) AS total_transaction_value,
                ROUND(AVG(t.amount), 2) AS avg_transaction_value
            FROM customer_information c
            INNER JOIN `transaction` t ON c.customer_id = t.customer_id
            INNER JOIN branch b ON c.branch_id = b.branch_id
            WHERE t.status = 'Completed' {seg_clause}
            GROUP BY c.customer_id, c.customer_code, c.customer_name, c.customer_segment, b.branch_name
            ORDER BY total_transaction_value {order_dir}
            LIMIT {limit_n}
            """.strip(),
            follow_ups=[
                "Show monthly transaction value trends.",
                "Show transaction value by branch.",
                "Compare retail and SME onboarding volumes.",
            ],
        )

    # 6. Transaction breakdown by channel
    if has_tx and has_channel:
        return PlannedQuery(
            intent="transactions_by_channel",
            engine_used="semantic_planner",
            sql="""
            SELECT
                channel,
                COUNT(*) AS transaction_count,
                ROUND(SUM(amount), 2) AS total_value,
                ROUND(AVG(amount), 2) AS avg_value
            FROM `transaction`
            WHERE status = 'Completed'
            GROUP BY channel
            ORDER BY total_value DESC
            """.strip(),
            follow_ups=[
                "Show transaction volume by transaction type.",
                "Show the top five customers by transaction value.",
                "Show monthly transaction value trends.",
            ],
        )

    # 7. Transaction breakdown by type
    if has_tx and has_tx_type:
        return PlannedQuery(
            intent="transactions_by_type",
            engine_used="semantic_planner",
            sql="""
            SELECT
                transaction_type,
                COUNT(*) AS transaction_count,
                ROUND(SUM(amount), 2) AS total_value,
                ROUND(AVG(amount), 2) AS avg_value
            FROM `transaction`
            WHERE status = 'Completed'
            GROUP BY transaction_type
            ORDER BY total_value DESC
            """.strip(),
            follow_ups=[
                "Show transactions by channel.",
                "Show the top five customers by transaction value.",
                "Show transaction value by branch.",
            ],
        )

    # 8. Transaction value by branch
    if has_tx and has_branch:
        return PlannedQuery(
            intent="transactions_by_branch",
            engine_used="semantic_planner",
            sql="""
            SELECT
                b.branch_code,
                b.branch_name,
                b.region,
                COUNT(t.transaction_id) AS transaction_count,
                ROUND(COALESCE(SUM(t.amount), 0), 2) AS total_transaction_value
            FROM branch b
            LEFT JOIN `transaction` t ON b.branch_id = t.branch_id AND t.status = 'Completed'
            GROUP BY b.branch_id, b.branch_code, b.branch_name, b.region
            ORDER BY total_transaction_value DESC
            """.strip(),
            follow_ups=[
                "Which branches have the highest rejection rate?",
                "Show the top five customers by transaction value.",
                "Show transactions by channel.",
            ],
        )

    # 9. Transaction value by customer segment
    if has_tx and has_segment:
        return PlannedQuery(
            intent="transactions_by_segment",
            engine_used="semantic_planner",
            sql="""
            SELECT
                c.customer_segment,
                COUNT(DISTINCT c.customer_id) AS active_customers,
                COUNT(t.transaction_id) AS transaction_count,
                ROUND(SUM(t.amount), 2) AS total_transaction_value,
                ROUND(AVG(t.amount), 2) AS avg_transaction_value
            FROM customer_information c
            INNER JOIN `transaction` t ON c.customer_id = t.customer_id
            WHERE t.status = 'Completed'
            GROUP BY c.customer_segment
            ORDER BY total_transaction_value DESC
            """.strip(),
            follow_ups=[
                "Show the top five customers by transaction value.",
                "Compare retail and SME onboarding volumes.",
                "Show monthly onboarding applications by customer segment.",
            ],
        )

    # 10. Monthly transaction volume trend
    if has_tx and has_monthly:
        return PlannedQuery(
            intent="monthly_transactions",
            engine_used="semantic_planner",
            sql="""
            SELECT
                DATE_FORMAT(transaction_date, '%Y-%m') AS month,
                COUNT(*) AS transaction_count,
                ROUND(SUM(amount), 2) AS total_transaction_value,
                ROUND(AVG(amount), 2) AS avg_transaction_value
            FROM `transaction`
            WHERE status = 'Completed'
            GROUP BY DATE_FORMAT(transaction_date, '%Y-%m')
            ORDER BY month ASC
            """.strip(),
            follow_ups=[
                "Show the top five customers by transaction value.",
                "Show transactions by channel.",
                "Show monthly onboarding applications by customer segment.",
            ],
        )

    # 11. Risk rating distribution
    if has_risk:
        return PlannedQuery(
            intent="customer_risk_distribution",
            engine_used="semantic_planner",
            sql="""
            SELECT
                risk_rating,
                customer_segment,
                COUNT(*) AS customer_count,
                SUM(CASE WHEN onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_count,
                ROUND(AVG(monthly_income_usd), 2) AS avg_monthly_income_usd
            FROM customer_information
            GROUP BY risk_rating, customer_segment
            ORDER BY FIELD(risk_rating, 'High', 'Medium', 'Low'), customer_segment
            """.strip(),
            follow_ups=[
                "Which branches have the highest rejection rate?",
                "What are the top rejection reasons?",
                "Compare retail and SME onboarding volumes.",
            ],
        )

    # 12. Onboarding channel / turnaround / status summary via customer_onboarding
    if has_onboarding and (has_channel or any(w in q for w in ("turnaround", "processing", "days", "stage", "officer"))):
        if has_channel:
            return PlannedQuery(
                intent="onboarding_by_channel",
                engine_used="semantic_planner",
                sql="""
                SELECT
                    onboarding_channel,
                    COUNT(*) AS application_count,
                    SUM(CASE WHEN onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_count,
                    ROUND(AVG(processing_days), 1) AS avg_processing_days
                FROM customer_onboarding
                GROUP BY onboarding_channel
                ORDER BY application_count DESC
                """.strip(),
                follow_ups=[
                    "Show monthly onboarding applications by customer segment.",
                    "Which branches have the highest rejection rate?",
                    "Compare retail and SME onboarding volumes.",
                ],
            )
        return PlannedQuery(
            intent="onboarding_processing_summary",
            engine_used="semantic_planner",
            sql="""
            SELECT
                kyc_stage,
                COUNT(*) AS application_count,
                ROUND(AVG(processing_days), 1) AS avg_processing_days
            FROM customer_onboarding
            GROUP BY kyc_stage
            ORDER BY application_count DESC
            """.strip(),
            follow_ups=[
                "Show monthly onboarding applications by customer segment.",
                "Compare retail and SME onboarding volumes.",
                "Which branches have the highest rejection rate?",
            ],
        )

    if has_onboarding and any(w in q for w in ("list", "recent", "latest", "details", "all applications")):
        limit_n = _extract_limit(q, default=15, max_cap=50)
        return PlannedQuery(
            intent="customer_onboarding_list",
            engine_used="semantic_planner",
            sql=f"""
            SELECT
                o.application_code,
                c.customer_name,
                o.customer_segment,
                b.branch_name,
                o.onboarding_channel,
                o.onboarding_status,
                o.kyc_stage,
                o.application_date,
                o.processing_days
            FROM customer_onboarding o
            INNER JOIN customer_information c ON o.customer_id = c.customer_id
            INNER JOIN branch b ON o.branch_id = b.branch_id
            ORDER BY o.application_date DESC, o.onboarding_id DESC
            LIMIT {limit_n}
            """.strip(),
            follow_ups=[
                "Show monthly onboarding applications by customer segment.",
                "Which branches have the highest rejection rate?",
                "Compare retail and SME onboarding volumes.",
            ],
        )

    if has_onboarding:
        return PlannedQuery(
            intent="onboarding_status_summary",
            engine_used="semantic_planner",
            sql="""
            SELECT
                onboarding_status,
                COUNT(*) AS application_count,
                ROUND(AVG(processing_days), 1) AS avg_processing_days,
                ROUND(
                    COUNT(*) * 100.0 / NULLIF((SELECT COUNT(*) FROM customer_onboarding), 0),
                    2
                ) AS share_pct
            FROM customer_onboarding
            GROUP BY onboarding_status
            ORDER BY application_count DESC
            """.strip(),
            follow_ups=[
                "Show monthly onboarding applications by customer segment.",
                "Which branches have the highest rejection rate?",
                "Compare retail and SME onboarding volumes.",
            ],
        )

    # 13. Branch overview
    if has_branch:
        return PlannedQuery(
            intent="branch_overview",
            engine_used="semantic_planner",
            sql="""
            SELECT
                b.branch_code,
                b.branch_name,
                b.city,
                b.region,
                b.manager_name,
                COUNT(DISTINCT c.customer_id) AS customer_applications,
                ROUND(COALESCE(SUM(CASE WHEN t.status = 'Completed' THEN t.amount ELSE 0 END), 0), 2) AS completed_tx_value
            FROM branch b
            LEFT JOIN customer_information c ON b.branch_id = c.branch_id
            LEFT JOIN `transaction` t ON b.branch_id = t.branch_id
            GROUP BY b.branch_id, b.branch_code, b.branch_name, b.city, b.region, b.manager_name
            ORDER BY completed_tx_value DESC
            """.strip(),
            follow_ups=[
                "Which branches have the highest rejection rate?",
                "Show transaction value by branch.",
                "Show the top five customers by transaction value.",
            ],
        )

    # 14. General transaction summary or customer summary fallback
    if has_tx:
        return PlannedQuery(
            intent="transaction_summary_by_status",
            engine_used="semantic_planner",
            sql="""
            SELECT
                status,
                COUNT(*) AS transaction_count,
                ROUND(SUM(amount), 2) AS total_value,
                ROUND(AVG(amount), 2) AS avg_value
            FROM `transaction`
            GROUP BY status
            ORDER BY total_value DESC
            """.strip(),
            follow_ups=[
                "Show the top five customers by transaction value.",
                "Show monthly transaction trends.",
                "Show transactions by channel.",
            ],
        )

    # Check if the question relates to the banking analytics domain before falling back
    if not any(re.search(rf"\b{re.escape(kw)}\b", q) for kw in _DOMAIN_KEYWORDS):
        raise InvalidQuestionError(
            "I couldn't match your question to the banking analytics data (branches, customer onboarding, or transactions). "
            "Please ask a business question related to onboarding, branches, customer segments, or transactions."
        )

    # Default executive summary across customer segments
    return PlannedQuery(
        intent="segment_overview",
        engine_used="semantic_planner",
        sql="""
        SELECT
            c.customer_segment,
            COUNT(DISTINCT c.customer_id) AS total_customers,
            SUM(CASE WHEN c.onboarding_status = 'Approved' THEN 1 ELSE 0 END) AS approved_customers,
            SUM(CASE WHEN c.onboarding_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_customers,
            ROUND(AVG(c.monthly_income_usd), 2) AS avg_monthly_income_usd
        FROM customer_information c
        GROUP BY c.customer_segment
        ORDER BY total_customers DESC
        """.strip(),
        follow_ups=[
            "Show monthly onboarding applications by customer segment.",
            "Which branches have the highest rejection rate?",
            "Compare retail and SME onboarding volumes.",
            "Show the top five customers by transaction value.",
        ],
    )


def _strip_sql_fences(raw: str) -> str:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip().rstrip(";").strip()


def _generate_with_openai(
    question: str,
    history: list[ConversationMessage],
    settings: Settings,
) -> str:
    messages: list[dict[str, str]] = [{"role": "system", "content": SCHEMA_PROMPT}]
    for turn in history[-4:]:
        messages.append({"role": turn.role, "content": turn.content})
    messages.append({"role": "user", "content": question})

    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        json={
            "model": settings.openai_model,
            "temperature": 0,
            "messages": messages,
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return _strip_sql_fences(data["choices"][0]["message"]["content"])


def _generate_with_gemini(
    question: str,
    history: list[ConversationMessage],
    settings: Settings,
) -> str:
    history_block = "\n".join(f"{t.role.upper()}: {t.content}" for t in history[-4:])
    prompt = f"{SCHEMA_PROMPT}\n\nRecent context:\n{history_block}\n\nQuestion: {question}"

    resp = httpx.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent",
        params={"key": settings.gemini_api_key},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0},
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return _strip_sql_fences(text)


def generate_sql_plan(
    question: str,
    history: list[ConversationMessage] | None = None,
    settings: Settings | None = None,
) -> PlannedQuery:
    """Generate a SQL query plan via configured LLM or deterministic semantic planner."""
    cfg = settings or get_settings()
    hist = history or []

    if cfg.llm_provider == "openai" and cfg.openai_api_key:
        try:
            sql = _generate_with_openai(question, hist, cfg)
            return PlannedQuery(
                intent="llm_generated_analytics",
                sql=sql,
                engine_used="openai",
                follow_ups=[
                    "Show monthly onboarding applications by customer segment.",
                    "Which branches have the highest rejection rate?",
                    "Show the top five customers by transaction value.",
                ],
            )
        except Exception:
            pass

    if cfg.llm_provider == "gemini" and cfg.gemini_api_key:
        try:
            sql = _generate_with_gemini(question, hist, cfg)
            return PlannedQuery(
                intent="llm_generated_analytics",
                sql=sql,
                engine_used="gemini",
                follow_ups=[
                    "Show monthly onboarding applications by customer segment.",
                    "Which branches have the highest rejection rate?",
                    "Show the top five customers by transaction value.",
                ],
            )
        except Exception:
            pass

    return _plan_deterministic(question, hist)
