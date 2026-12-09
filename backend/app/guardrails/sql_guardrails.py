"""SQL AST & token guardrails enforcing strict read-only MySQL analytics."""

import re
from dataclasses import dataclass
from typing import Any

import sqlparse
from sqlparse.sql import Identifier, IdentifierList, Parenthesis, Statement, Token
from sqlparse.tokens import Comment, DML, Keyword, Name, Number, Punctuation, String, Whitespace

from app.guardrails.nl_guardrails import GuardrailViolationError
from app.schemas.analytics import GuardrailCheck

ALLOWED_DATABASE = "conversational_analyst"

ALLOWED_TABLES: frozenset[str] = frozenset(
    {"branch", "customer_information", "customer_onboarding", "transaction"}
)

ALLOWED_COLUMNS: dict[str, frozenset[str]] = {
    "branch": frozenset(
        {
            "branch_id",
            "branch_code",
            "branch_name",
            "city",
            "region",
            "country",
            "manager_name",
            "opened_date",
            "is_active",
            "created_at",
        }
    ),
    "customer_information": frozenset(
        {
            "customer_id",
            "branch_id",
            "customer_code",
            "customer_name",
            "customer_segment",
            "onboarding_status",
            "application_date",
            "onboarding_date",
            "rejection_reason",
            "risk_rating",
            "kyc_verified",
            "monthly_income_usd",
            "email",
            "phone",
            "created_at",
        }
    ),
    "customer_onboarding": frozenset(
        {
            "onboarding_id",
            "customer_id",
            "branch_id",
            "application_code",
            "customer_segment",
            "onboarding_status",
            "onboarding_channel",
            "kyc_stage",
            "application_date",
            "decision_date",
            "processing_days",
            "rejection_reason",
            "assigned_officer",
            "created_at",
        }
    ),
    "transaction": frozenset(
        {
            "transaction_id",
            "customer_id",
            "branch_id",
            "reference_code",
            "transaction_date",
            "transaction_type",
            "amount",
            "currency",
            "channel",
            "status",
            "description",
            "created_at",
        }
    ),
}

PII_COLUMNS: frozenset[str] = frozenset({"email", "phone"})

_BLOCKED_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "TRUNCATE",
        "CREATE",
        "REPLACE",
        "MERGE",
        "RENAME",
        "GRANT",
        "REVOKE",
        "CALL",
        "EXEC",
        "EXECUTE",
        "PREPARE",
        "DEALLOCATE",
        "SET",
        "USE",
        "SHOW",
        "DESCRIBE",
        "DESC_TABLE",
        "EXPLAIN",
        "LOCK",
        "UNLOCK",
        "LOAD",
        "HANDLER",
        "OUTFILE",
        "DUMPFILE",
        "INTO",
        "DO",
        "PURGE",
        "RESET",
        "FLUSH",
        "KILL",
        "SHUTDOWN",
        "START",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
    }
)

_BLOCKED_SYSTEM_SCHEMAS: frozenset[str] = frozenset(
    {"information_schema", "mysql", "performance_schema", "sys"}
)

_BLOCKED_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "sql_evasion_functions",
        re.compile(
            r"\b(sleep|benchmark|get_lock|release_lock|is_free_lock|load_file"
            r"|unhex|char|extractvalue|updatexml|user|current_user|session_user|version)\s*\(",
            re.IGNORECASE,
        ),
        "Potentially unsafe SQL function call is blocked.",
    ),
    (
        "sql_system_variables",
        re.compile(r"@@\w+", re.IGNORECASE),
        "Reading MySQL system variables (@@...) is blocked.",
    ),
    (
        "sql_hex_literal",
        re.compile(r"\b0x[0-9a-fA-F]{4,}\b"),
        "Hex-encoded SQL literals are blocked.",
    ),
    (
        "sql_file_export",
        re.compile(r"\binto\s+(outfile|dumpfile)\b", re.IGNORECASE),
        "File export clauses (INTO OUTFILE / DUMPFILE) are blocked.",
    ),
    (
        "sql_row_locking",
        re.compile(r"\b(?:for\s+(?:update|share)|lock\s+in\s+share\s+mode)\b", re.IGNORECASE),
        "Row-locking clauses (FOR UPDATE / FOR SHARE / LOCK IN SHARE MODE) are blocked.",
    ),
)

_LIMIT_AT_END_RE = re.compile(
    r"(?is)\bLIMIT\s+(?:(?P<offset>\d+)\s*,\s*)?(?P<count>\d+)(?:\s+OFFSET\s+(?P<offset_kw>\d+))?\s*$"
)


@dataclass(frozen=True)
class SanitizedSQLResult:
    """Validated and normalized SQL query plus audit metadata."""

    sql: str
    tables_accessed: list[str]
    row_limit_applied: int
    checks: list[GuardrailCheck]


def _strip_quotes(ident: str) -> str:
    return ident.strip().strip("`").strip('"').strip("'")


def _contains_comments(statement: Statement) -> bool:
    for token in statement.flatten():
        if token.ttype in Comment:
            return True
    return False


def _extract_cte_names(statement: Statement) -> set[str]:
    """Collect CTE names declared in a leading WITH clause."""
    cte_names: set[str] = set()
    tokens = [t for t in statement.tokens if not t.is_whitespace]
    if not tokens or tokens[0].normalized.upper() != "WITH":
        return cte_names

    expect_cte_name = True
    for token in tokens[1:]:
        if token.ttype in Keyword and token.normalized.upper() == "RECURSIVE":
            continue
        if token.ttype in DML and token.normalized.upper() == "SELECT":
            break
        if expect_cte_name:
            if isinstance(token, Identifier):
                cte_names.add(_strip_quotes(token.get_real_name() or token.value).lower())
                expect_cte_name = False
            elif isinstance(token, IdentifierList):
                for sub in token.get_identifiers():
                    cte_names.add(_strip_quotes(sub.get_real_name() or sub.value).lower())
                expect_cte_name = False
        elif token.ttype is Punctuation and token.value == ",":
            expect_cte_name = True
    return cte_names


def _extract_tables_from_tokens(tokens: list[Token], cte_names: set[str], tables_out: set[str]) -> None:
    """Recursively extract physical table names referenced in FROM / JOIN clauses."""
    after_from_or_join = False
    for token in tokens:
        if token.is_whitespace:
            continue

        if isinstance(token, Parenthesis):
            _extract_tables_from_tokens(list(token.tokens), cte_names, tables_out)
            after_from_or_join = False
            continue

        upper_val = token.normalized.upper() if hasattr(token, "normalized") else token.value.upper()

        if token.is_keyword and upper_val in {
            "FROM",
            "JOIN",
            "INNER JOIN",
            "LEFT JOIN",
            "LEFT OUTER JOIN",
            "RIGHT JOIN",
            "RIGHT OUTER JOIN",
            "FULL JOIN",
            "FULL OUTER JOIN",
            "CROSS JOIN",
            "STRAIGHT_JOIN",
        }:
            after_from_or_join = True
            continue

        if after_from_or_join:
            if isinstance(token, Identifier):
                # Recurse into any subquery parenthesis nested inside the identifier
                for sub_tok in token.tokens:
                    if isinstance(sub_tok, Parenthesis):
                        _extract_tables_from_tokens(list(sub_tok.tokens), cte_names, tables_out)
                # Could be schema.table alias or table alias
                parts = [_strip_quotes(p) for p in token.value.split()[0].split(".")]
                if len(parts) == 2:
                    schema_name, table_name = parts[0].lower(), parts[1].lower()
                    if schema_name in _BLOCKED_SYSTEM_SCHEMAS or schema_name != ALLOWED_DATABASE:
                        raise GuardrailViolationError(
                            f"Access to schema '{schema_name}' is not allowed."
                        )
                    tables_out.add(table_name)
                elif len(parts) == 1:
                    table_name = parts[0].lower()
                    if table_name not in cte_names and not table_name.startswith("("):
                        tables_out.add(table_name)
                after_from_or_join = False
                continue

            if isinstance(token, IdentifierList):
                for ident in token.get_identifiers():
                    if hasattr(ident, "tokens"):
                        for sub_tok in ident.tokens:
                            if isinstance(sub_tok, Parenthesis):
                                _extract_tables_from_tokens(list(sub_tok.tokens), cte_names, tables_out)
                    raw = ident.value.strip().split()[0]
                    parts = [_strip_quotes(p) for p in raw.split(".")]
                    if len(parts) == 2:
                        schema_name, table_name = parts[0].lower(), parts[1].lower()
                        if schema_name in _BLOCKED_SYSTEM_SCHEMAS or schema_name != ALLOWED_DATABASE:
                            raise GuardrailViolationError(
                                f"Access to schema '{schema_name}' is not allowed."
                            )
                        tables_out.add(table_name)
                    elif len(parts) == 1:
                        table_name = parts[0].lower()
                        if table_name not in cte_names and not table_name.startswith("("):
                            tables_out.add(table_name)
                after_from_or_join = False
                continue

            # Handle SQL keyword used as table name without quotes (e.g. FROM transaction)
            if token.ttype in (Keyword, Name) and upper_val == "TRANSACTION":
                tables_out.add("transaction")
                after_from_or_join = False
                continue

            if token.ttype is Punctuation and token.value == "(":
                after_from_or_join = False
                continue

            after_from_or_join = False
            continue

        if hasattr(token, "tokens"):
            _extract_tables_from_tokens(list(token.tokens), cte_names, tables_out)


def _enforce_limit(sql: str, max_rows: int) -> tuple[str, int]:
    """Ensure the outer SELECT statement has a LIMIT <= max_rows."""
    match = _LIMIT_AT_END_RE.search(sql)
    if not match:
        return f"{sql} LIMIT {max_rows}", max_rows

    count = int(match.group("count"))
    if count <= max_rows:
        return sql, count

    offset = match.group("offset")
    offset_kw = match.group("offset_kw")
    if offset is not None:
        replacement = f"LIMIT {offset}, {max_rows}"
    elif offset_kw is not None:
        replacement = f"LIMIT {max_rows} OFFSET {offset_kw}"
    else:
        replacement = f"LIMIT {max_rows}"

    capped_sql = sql[: match.start()] + replacement
    return capped_sql, max_rows


def validate_and_sanitize_sql(raw_sql: str, max_rows: int = 100) -> SanitizedSQLResult:
    """Validate SQL against strict read-only guardrails and enforce row limits.

    Raises GuardrailViolationError on any policy violation.
    """
    checks: list[GuardrailCheck] = []

    if not raw_sql or not raw_sql.strip():
        raise GuardrailViolationError(
            "SQL query cannot be empty.",
            [GuardrailCheck(name="sql_non_empty", passed=False, detail="Empty SQL query.")],
        )

    sql_clean = raw_sql.strip()
    if len(sql_clean) > 4000:
        raise GuardrailViolationError(
            "SQL query exceeds maximum length of 4000 characters.",
            [GuardrailCheck(name="sql_length", passed=False, detail="Query too long.")],
        )

    for rule_name, pattern, reason in _BLOCKED_PATTERNS:
        if pattern.search(sql_clean):
            raise GuardrailViolationError(
                reason,
                checks + [GuardrailCheck(name=rule_name, passed=False, detail=reason)],
            )
    checks.append(
        GuardrailCheck(
            name="sql_safe_expressions",
            passed=True,
            detail="No unsafe functions, system variables, or hex literals detected.",
        )
    )

    parsed_statements = [stmt for stmt in sqlparse.parse(sql_clean) if stmt.value.strip()]
    if len(parsed_statements) != 1:
        raise GuardrailViolationError(
            "Only a single SQL statement is allowed; stacked queries are blocked.",
            checks + [GuardrailCheck(name="sql_single_statement", passed=False, detail="Multiple statements.")],
        )

    statement = parsed_statements[0]
    if _contains_comments(statement):
        raise GuardrailViolationError(
            "SQL comments (--, /* */, #) are blocked by guardrail policy.",
            checks + [GuardrailCheck(name="sql_no_comments", passed=False, detail="Comments found.")],
        )

    # Strip trailing semicolon only if there is a single statement
    normalized_sql = statement.value.strip().rstrip(";").strip()
    if ";" in normalized_sql:
        # Check whether semicolon exists outside string literals
        reparsed = sqlparse.parse(normalized_sql)[0]
        for tok in reparsed.flatten():
            if tok.ttype is Punctuation and tok.value == ";" and tok.ttype not in String:
                raise GuardrailViolationError(
                    "Semicolons inside or separating statements are not allowed.",
                    checks + [GuardrailCheck(name="sql_single_statement", passed=False, detail="Extra semicolon.")],
                )

    checks.append(
        GuardrailCheck(
            name="sql_single_statement",
            passed=True,
            detail="Verified single statement with no comments.",
        )
    )

    # Verify statement type is SELECT (or WITH ... SELECT)
    stmt_type = statement.get_type()
    first_meaningful = next((t for t in statement.tokens if not t.is_whitespace), None)
    starts_with_select_or_with = (
        first_meaningful is not None
        and first_meaningful.normalized.upper() in {"SELECT", "WITH"}
    )
    if stmt_type != "SELECT" or not starts_with_select_or_with:
        raise GuardrailViolationError(
            f"Only read-only SELECT and WITH queries are permitted (received '{stmt_type}').",
            checks + [GuardrailCheck(name="sql_select_or_with_only", passed=False, detail=f"Type: {stmt_type}")],
        )

    # Scan flattened tokens for any blocked DML/DDL/Admin keywords outside string/identifier literals
    for tok in statement.flatten():
        if tok.ttype in String or tok.ttype in Number or tok.ttype in Whitespace:
            continue
        if tok.value.startswith("`") and tok.value.endswith("`"):
            continue
        if tok.ttype in (Keyword, DML, Keyword.DDL, Keyword.DML) and tok.normalized.upper() in _BLOCKED_KEYWORDS:
            raise GuardrailViolationError(
                f"Blocked SQL keyword '{tok.normalized.upper()}' detected. Only SELECT and WITH queries are allowed.",
                checks + [GuardrailCheck(name="sql_select_or_with_only", passed=False, detail=f"Blocked: {tok.normalized.upper()}")],
            )

    checks.append(
        GuardrailCheck(
            name="sql_select_or_with_only",
            passed=True,
            detail="Verified read-only SELECT / WITH query; DML/DDL/Admin statements blocked.",
        )
    )

    # Table allowlist verification
    cte_names = _extract_cte_names(statement)
    tables_set: set[str] = set()
    try:
        _extract_tables_from_tokens(list(statement.tokens), cte_names, tables_set)
    except GuardrailViolationError as exc:
        raise GuardrailViolationError(
            exc.message,
            checks + [GuardrailCheck(name="sql_table_allowlist", passed=False, detail=exc.message)],
        ) from exc

    if not tables_set:
        raise GuardrailViolationError(
            "Query must reference at least one approved business table.",
            checks + [GuardrailCheck(name="sql_table_allowlist", passed=False, detail="No table referenced.")],
        )

    disallowed = sorted(t for t in tables_set if t not in ALLOWED_TABLES)
    if disallowed:
        msg = f"Table(s) not in allowlist: {', '.join(disallowed)}. Allowed: {', '.join(sorted(ALLOWED_TABLES))}."
        raise GuardrailViolationError(
            msg,
            checks + [GuardrailCheck(name="sql_table_allowlist", passed=False, detail=msg)],
        )

    tables_accessed = sorted(tables_set)
    checks.append(
        GuardrailCheck(
            name="sql_table_allowlist",
            passed=True,
            detail=f"All accessed tables approved: {', '.join(tables_accessed)}.",
        )
    )

    final_sql, applied_limit = _enforce_limit(normalized_sql, max_rows=max_rows)
    checks.append(
        GuardrailCheck(
            name="sql_row_limit",
            passed=True,
            detail=f"Row limit enforced (LIMIT {applied_limit}, cap={max_rows}).",
        )
    )

    return SanitizedSQLResult(
        sql=final_sql,
        tables_accessed=tables_accessed,
        row_limit_applied=applied_limit,
        checks=checks,
    )


def _mask_email(value: str) -> str:
    if "@" not in value:
        return "***"
    local, domain = value.split("@", 1)
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def _mask_phone(value: str) -> str:
    digits = [ch for ch in value if ch.isdigit()]
    tail = "".join(digits[-4:]) if len(digits) >= 4 else "****"
    return f"***-***-{tail}"


def mask_pii_rows(rows: list[dict[str, Any]], enabled: bool = True) -> tuple[list[dict[str, Any]], bool]:
    """Mask PII columns (email, phone) in result rows if present."""
    if not enabled or not rows:
        return rows, False

    masked_any = False
    sanitized_rows: list[dict[str, Any]] = []
    for row in rows:
        new_row = dict(row)
        for key, val in row.items():
            lower_key = key.lower()
            if val is None:
                continue
            if "email" in lower_key and isinstance(val, str):
                new_row[key] = _mask_email(val)
                masked_any = True
            elif "phone" in lower_key and isinstance(val, str):
                new_row[key] = _mask_phone(val)
                masked_any = True
        sanitized_rows.append(new_row)

    return sanitized_rows, masked_any
