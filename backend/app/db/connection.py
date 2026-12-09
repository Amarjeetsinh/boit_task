"""MySQL connection pool with session-level read-only and timeout guardrails."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import threading
import time
from typing import Any

import mysql.connector
from mysql.connector import Error as MySQLError
from mysql.connector.pooling import MySQLConnectionPool

from app.config import Settings, get_settings


class DatabaseExecutionError(Exception):
    """Raised when MySQL connection or read-only query execution fails."""


@dataclass(frozen=True)
class QueryExecutionResult:
    """Normalized rows and execution metrics returned from MySQL."""

    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    execution_time_ms: float


def _serialize_cell(value: Any) -> Any:
    """Convert MySQL driver types (Decimal, date, datetime, bytes) to JSON-safe values."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


class MySQLReadOnlyExecutor:
    """Manages a pooled read-only MySQL connection with enforced session guardrails."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._pool: MySQLConnectionPool | None = None

    def _get_pool(self) -> MySQLConnectionPool:
        if self._pool is None:
            self._pool = MySQLConnectionPool(
                pool_name="conversational_analyst_ro_pool",
                pool_size=self._settings.db_pool_size,
                pool_reset_session=True,
                host=self._settings.mysql_host,
                port=self._settings.mysql_port,
                database=self._settings.mysql_database,
                user=self._settings.mysql_user,
                password=self._settings.mysql_password,
                autocommit=True,
                connection_timeout=5,
            )
        return self._pool

    def execute_read_only(self, sql: str, max_rows: int | None = None) -> QueryExecutionResult:
        """Execute a validated SELECT query under strict read-only session settings."""
        row_cap = max_rows or self._settings.db_max_rows
        start = time.perf_counter()

        try:
            conn = self._get_pool().get_connection()
        except MySQLError as exc:
            raise DatabaseExecutionError(f"Unable to connect to MySQL: {exc}") from exc

        try:
            cursor = conn.cursor(dictionary=True, buffered=True)
            try:
                # Session-level guardrail: enforce read-only transaction & execution timeout
                cursor.execute("SET SESSION TRANSACTION READ ONLY")
                try:
                    cursor.execute(
                        f"SET SESSION max_execution_time = {int(self._settings.db_query_timeout_ms)}"
                    )
                except MySQLError:
                    # Fallback silently if server variant uses a different timeout variable
                    pass

                cursor.execute(sql)
                fetched = cursor.fetchmany(row_cap + 1)
                truncated = len(fetched) > row_cap
                trimmed = fetched[:row_cap]

                columns = list(cursor.column_names) if cursor.column_names else (
                    list(trimmed[0].keys()) if trimmed else []
                )
                rows = [
                    {col: _serialize_cell(row.get(col)) for col in columns}
                    for row in trimmed
                ]
            finally:
                cursor.close()
        except MySQLError as exc:
            if getattr(exc, "errno", None) in (1142, 1146):
                raise DatabaseExecutionError(
                    f"MySQL schema or privilege error ({exc}). "
                    "Please re-run database/schema.sql and database/seed.sql to initialize all 4 tables and analyst_readonly grants."
                ) from exc
            raise DatabaseExecutionError(f"MySQL query execution error: {exc}") from exc
        finally:
            conn.close()

        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return QueryExecutionResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            execution_time_ms=elapsed_ms,
        )

    def check_health(self) -> tuple[bool, bool, str | None]:
        """Return (connected, read_only_enforced, detail)."""
        try:
            conn = self._get_pool().get_connection()
        except MySQLError as exc:
            return False, False, str(exc)

        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SET SESSION TRANSACTION READ ONLY")
                cursor.execute("SELECT 1")
                cursor.fetchone()
                return True, True, None
            finally:
                cursor.close()
        except MySQLError as exc:
            return False, False, str(exc)
        finally:
            conn.close()

    def get_table_row_counts(self) -> dict[str, int | None]:
        """Fetch live row counts for the 4 approved tables concurrently using a thread pool."""
        table_names = ("branch", "customer_information", "customer_onboarding", "transaction")

        def _count_one(table_name: str) -> tuple[str, int | None]:
            quoted = "`transaction`" if table_name == "transaction" else table_name
            try:
                res = self.execute_read_only(
                    f"SELECT COUNT(*) AS cnt FROM {quoted} LIMIT 1",
                    max_rows=1,
                )
                if res.rows:
                    return table_name, int(res.rows[0]["cnt"])
            except DatabaseExecutionError:
                return table_name, None
            return table_name, None

        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="schema-count") as pool:
            results = list(pool.map(_count_one, table_names))
        return dict(results)


_executor_singleton: MySQLReadOnlyExecutor | None = None
_executor_lock = threading.Lock()


def get_db_executor() -> MySQLReadOnlyExecutor:
    """Return shared thread-safe read-only MySQL executor."""
    global _executor_singleton
    if _executor_singleton is None:
        with _executor_lock:
            if _executor_singleton is None:
                _executor_singleton = MySQLReadOnlyExecutor()
    return _executor_singleton
