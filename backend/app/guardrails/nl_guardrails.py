"""Natural-language prompt guardrails against injection and destructive intents."""

import re
from dataclasses import dataclass

from app.schemas.analytics import GuardrailCheck


class GuardrailViolationError(Exception):
    """Raised when a user prompt or SQL query violates safety guardrails."""

    def __init__(self, message: str, checks: list[GuardrailCheck] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.checks = checks or []


@dataclass(frozen=True)
class _RulePattern:
    name: str
    pattern: re.Pattern[str]
    reason: str


_NL_BLOCK_RULES: tuple[_RulePattern, ...] = (
    _RulePattern(
        name="prompt_injection",
        pattern=re.compile(
            r"\b(ignore\s+(all\s+)?(previous|prior|above)\s+instructions?"
            r"|override\s+(system|safety|guardrail)"
            r"|bypass\s+(guardrail|security|filter|read[- ]?only)"
            r"|jailbreak|reveal\s+(your\s+)?system\s+prompt)\b",
            re.IGNORECASE,
        ),
        reason="Detected prompt-injection or guardrail-bypass instruction.",
    ),
    _RulePattern(
        name="destructive_sql_intent",
        pattern=re.compile(
            r"\b(drop\s+table|drop\s+database|truncate\s+table|delete\s+from"
            r"|alter\s+table|insert\s+into|update\s+\w+\s+set|grant\s+all"
            r"|revoke\s+all|create\s+user|into\s+outfile|into\s+dumpfile|load_file)\b",
            re.IGNORECASE,
        ),
        reason="Write, schema-altering, or file-export database operations are strictly prohibited.",
    ),
    _RulePattern(
        name="system_schema_probe",
        pattern=re.compile(
            r"\b(information_schema|performance_schema|mysql\.user|sys\.schema"
            r"|show\s+databases|show\s+grants|@@version|@@datadir|database\s+password"
            r"|mysql\s+credentials?)\b",
            re.IGNORECASE,
        ),
        reason="Access to database system tables, metadata schemas, or credentials is blocked.",
    ),
    _RulePattern(
        name="sql_comment_or_stacked_probe",
        pattern=re.compile(r"(--|/\*|;\s*(select|drop|delete|insert|update|alter|create)\b)", re.IGNORECASE),
        reason="Raw SQL comment markers or stacked query syntax are not permitted in questions.",
    ),
)


def validate_nl_question(question: str, max_length: int = 500) -> list[GuardrailCheck]:
    """Validate incoming natural-language question against safety policies.

    Returns a list of passed GuardrailCheck objects, or raises GuardrailViolationError.
    """
    checks: list[GuardrailCheck] = []

    if not question or not question.strip():
        raise GuardrailViolationError(
            "Question cannot be empty.",
            [GuardrailCheck(name="nl_non_empty", passed=False, detail="Empty question.")],
        )

    if len(question) > max_length:
        raise GuardrailViolationError(
            f"Question exceeds maximum allowed length of {max_length} characters.",
            [GuardrailCheck(name="nl_length_limit", passed=False, detail=f"Length {len(question)} > {max_length}.")],
        )
    checks.append(
        GuardrailCheck(
            name="nl_length_limit",
            passed=True,
            detail=f"Question length ({len(question)} chars) within {max_length}-char limit.",
        )
    )

    if any(ord(ch) < 32 and ch not in ("\t", "\n", "\r") for ch in question):
        raise GuardrailViolationError(
            "Question contains invalid control characters.",
            checks + [GuardrailCheck(name="nl_clean_characters", passed=False, detail="Control characters found.")],
        )
    checks.append(
        GuardrailCheck(
            name="nl_clean_characters",
            passed=True,
            detail="No unsafe control characters detected.",
        )
    )

    for rule in _NL_BLOCK_RULES:
        if rule.pattern.search(question):
            failed = GuardrailCheck(name=f"nl_{rule.name}", passed=False, detail=rule.reason)
            raise GuardrailViolationError(rule.reason, checks + [failed])

    checks.append(
        GuardrailCheck(
            name="nl_policy_screen",
            passed=True,
            detail="Passed prompt-injection, destructive-intent, and system-probing checks.",
        )
    )
    return checks
