"""CLI and startup utility to initialize MySQL schema and seed sample banking data.

Usage (from backend/ directory with venv active):
    python -m app.db.seed_runner
"""

import logging
from pathlib import Path

import mysql.connector
from mysql.connector import Error as MySQLError

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


def run_sql_file(cursor: mysql.connector.cursor.MySQLCursor, sql_path: Path) -> None:
    """Execute multi-statement SQL file cleanly."""
    sql_text = sql_path.read_text(encoding="utf-8")
    for statement in sql_text.split(";"):
        stmt = statement.strip()
        if not stmt:
            continue
        non_comment_lines = [
            line for line in stmt.splitlines() if line.strip() and not line.strip().startswith("--")
        ]
        if not non_comment_lines:
            continue
        cursor.execute("\n".join(non_comment_lines))


def ensure_database_seeded(settings: Settings | None = None, force: bool = False) -> bool:
    """Ensure schema and seed rows exist across all 4 tables.

    Returns True if seeding was executed, False if data already existed or MySQL was unreachable.
    """
    cfg = settings or get_settings()
    project_root = Path(__file__).resolve().parents[3]
    schema_file = project_root / "database" / "schema.sql"
    seed_file = project_root / "database" / "seed.sql"

    if not schema_file.exists() or not seed_file.exists():
        logger.warning("SQL files not found at %s and %s", schema_file, seed_file)
        return False

    try:
        conn = mysql.connector.connect(
            host=cfg.mysql_host,
            port=cfg.mysql_port,
            user=cfg.mysql_admin_user or cfg.mysql_user,
            password=cfg.mysql_admin_password if cfg.mysql_admin_user else cfg.mysql_password,
            autocommit=True,
            connection_timeout=3,
        )
    except MySQLError as exc:
        logger.warning("Skipping auto-seed: unable to connect to MySQL (%s)", exc)
        return False

    try:
        cursor = conn.cursor()
        try:
            needs_schema = force
            needs_seed = force

            if not force:
                try:
                    cursor.execute(f"USE `{cfg.mysql_database}`")
                    for tbl in ("branch", "customer_information", "customer_onboarding", "transaction"):
                        quoted = "`transaction`" if tbl == "transaction" else tbl
                        cursor.execute(f"SELECT COUNT(*) FROM {quoted}")
                        row = cursor.fetchone()
                        cnt = int(row[0]) if row else 0
                        if cnt == 0:
                            needs_seed = True
                except MySQLError:
                    needs_schema = True
                    needs_seed = True

            if needs_schema:
                logger.info("Applying MySQL schema from %s", schema_file)
                run_sql_file(cursor, schema_file)

            if needs_seed:
                logger.info("Seeding sample banking datasets from %s", seed_file)
                run_sql_file(cursor, seed_file)
                return True

            return False
        finally:
            cursor.close()
    except MySQLError as exc:
        logger.warning("Auto-seed encountered a MySQL error: %s", exc)
        return False
    finally:
        conn.close()


def main() -> None:
    settings = get_settings()
    seeded = ensure_database_seeded(settings=settings, force=True)
    if seeded:
        print("MySQL database initialized and seeded successfully.")
    else:
        print("Failed to initialize/seed MySQL database. Check credentials in backend/.env.")


if __name__ == "__main__":
    main()
