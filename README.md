# Conversational Analyst

A full-stack conversational business intelligence platform that lets users ask business questions in natural language and receive grounded answers, **KPI cards**, **interactive Bar/Line charts**, and **sortable data tables** backed by **MySQL**, **FastAPI**, **Pydantic**, **Celery**, **Redis**, and **React + TypeScript** — protected by multi-layered **database guardrails**, **multi-threaded concurrency**, and **request idempotency**.

> **Installation & Setup Guide:** See [SETUP.md](SETUP.md) for step-by-step instructions on Python virtual environments, `requirements.txt`, MySQL schema/seed import, Redis, Celery workers, and frontend startup.

---

## Table of Contents

1. [Core Capabilities & Example Questions](#core-capabilities--example-questions)
2. [System Architecture](#system-architecture)
3. [Database Schema & Sample Banking Datasets](#database-schema--sample-banking-datasets)
4. [Multi-Layered Database Guardrails](#multi-layered-database-guardrails)
5. [High-Traffic Architecture: Celery & Multi-Threading](#high-traffic-architecture-celery--multi-threading)
6. [Idempotency Architecture](#idempotency-architecture)
7. [Frontend Capabilities](#frontend-capabilities)
8. [API Reference](#api-reference)
9. [Project Structure](#project-structure)
10. [Testing & Verification](#testing--verification)

---

## Core Capabilities & Example Questions

- **Chat-Style Workspace:** Natural-language conversational interface with follow-up context tracking.
- **Automatic Table & Intent Routing:** Determines which tables among `branch`, `customer_information`, `customer_onboarding`, and `` `transaction` `` are relevant and constructs optimized MySQL queries (via the built-in deterministic semantic planner or optional OpenAI/Gemini LLM mode).
- **Multi-Format Grounded Outputs:** Presents results as textual answers + bullet highlights, interactive & downloadable **KPI cards**, **Bar charts**, **Line charts**, and sortable **Tables**.
- **Copy & Download Anywhere:** Copy answers, CSV/JSON data, KPI cards (PNG/text), and charts (PNG/SVG); download PNG, SVG, and CSV files.
- **Graceful Error Handling:** Friendly handling for malformed inputs (`422`), out-of-scope questions (`400` with suggested prompts), guardrail policy blocks (`403`), idempotency conflicts (`409`), and transient DB failures (`503` with one-click retry).

### Example Business Questions
- *"Show monthly onboarding applications by customer segment."*
- *"Which branches have the highest rejection rate?"*
- *"Compare retail and SME onboarding volumes."*
- *"Show the top five customers by transaction value."*
- *"Show transaction volume by channel."* / *"What are the most common rejection reasons?"*

---

## System Architecture

```mermaid
flowchart TD
    UI["React + TypeScript UI<br/>(Chat, Interactive KPI Cards, Bar/Line Charts, Sortable Table)"]
    API["FastAPI + Pydantic v2<br/>(/api/ask, /api/ask/async, /api/jobs, /api/guardrails/check)"]
    IDEM["Idempotency Layer<br/>(SHA-256 Fingerprint + Single-Flight Coalescing<br/>RedisIdempotencyStore / InMemoryIdempotencyStore)"]
    EXEC{"Execution Mode<br/>(EXECUTION_MODE)"}
    TP["Bounded ThreadPoolExecutor<br/>(WORKER_THREADS=8)"]
    CEL["Celery + Redis Broker<br/>(Multi-Threaded Worker Pool, task_acks_late=True)"]
    NLG["NL Input Guardrails<br/>(Prompt Injection, Destructive Intent, System Probe Screening)"]
    PLAN["Hybrid NL-to-SQL Engine<br/>(Semantic Query Planner / Optional OpenAI or Gemini)"]
    SQLG["SQL AST & Token Guardrails<br/>(sqlparse: SELECT/WITH Only, Table Allowlist, LIMIT Cap, PII Mask)"]
    DB[("MySQL 8.0<br/>analyst_readonly User<br/>SET SESSION TRANSACTION READ ONLY<br/>max_execution_time=5000ms")]
    SYN["Grounded Answer Synthesizer<br/>(Executive Narrative, KPI Metrics, Chart Config)"]

    UI -->|"POST /api/ask + Idempotency-Key"| API
    API --> IDEM
    IDEM -->|"Replayed / Coalesced Hit"| API
    IDEM -->|"Leader Request"| EXEC
    EXEC -->|"threaded"| TP
    EXEC -->|"celery"| CEL
    TP --> NLG
    CEL --> NLG
    NLG --> PLAN
    PLAN --> SQLG
    SQLG --> DB
    DB --> SYN
    SYN --> IDEM
    IDEM --> API
    API --> UI
```

---

## Database Schema & Sample Banking Datasets

Defined in [database/schema.sql](database/schema.sql) and populated by [database/seed.sql](database/seed.sql) (with CSV snapshots and engineering documentation in [database/datasets/README.md](database/datasets/README.md)).

### Relational Tables & Foreign Keys

1. **`branch`** *(8 branches across US regions)*
   - PK: `branch_id`
   - Columns: `branch_code` (UNIQUE), `branch_name`, `city`, `region`, `country`, `manager_name`, `opened_date`, `is_active`
2. **`customer_information`** *(64 customers across Retail, SME, and Corporate)*
   - PK: `customer_id`
   - FK: **`branch_id` → `branch.branch_id`** (`fk_customer_branch`)
   - Columns: `customer_code` (UNIQUE), `customer_name`, `customer_segment`, `onboarding_status`, `application_date`, `onboarding_date`, `rejection_reason`, `risk_rating`, `kyc_verified`, `monthly_income_usd`, `email` *(PII)*, `phone` *(PII)*
3. **`customer_onboarding`** *(64 onboarding workflow applications)*
   - PK: `onboarding_id`
   - FKs: **`customer_id` → `customer_information.customer_id`** (`fk_onboarding_customer`), **`branch_id` → `branch.branch_id`** (`fk_onboarding_branch`)
   - Columns: `application_code` (UNIQUE), `customer_segment`, `onboarding_status`, `onboarding_channel` (`Branch`, `Digital`, `Partner`, `Relationship Manager`), `kyc_stage`, `application_date`, `decision_date`, `processing_days`, `rejection_reason`, `assigned_officer`
4. **`` `transaction` ``** *(90 banking transactions)*
   - PK: `transaction_id`
   - FKs: **`customer_id` → `customer_information.customer_id`** (`fk_tx_customer`), **`branch_id` → `branch.branch_id`** (`fk_tx_branch`)
   - Columns: `reference_code` (UNIQUE), `transaction_date`, `transaction_type` (`Deposit`, `Withdrawal`, `Transfer`, `Payment`, `Loan Disbursement`, `FX`), `amount` (`CHECK amount > 0`), `currency`, `channel` (`Mobile`, `Web`, `Branch`, `ATM`), `status` (`Completed`, `Pending`, `Failed`, `Reversed`), `description`

### Three Logically Distinct Datasets
- **Dataset 1 — Customer & Branch Information:** `branch` + `customer_information`
- **Dataset 2 — Onboarding Applications:** `customer_onboarding`
- **Dataset 3 — Transactions:** `` `transaction` ``

All datasets enforce referential integrity (`ON UPDATE CASCADE`, `ON DELETE RESTRICT`) and temporal consistency (`application_date <= decision_date`, `onboarding_date <= transaction_date`, transactions only for `Approved` customers).

---

## Multi-Layered Database Guardrails

Every query passes through **three independent security & safety layers** before and during execution:

### 1. Natural-Language Input Guardrails ([nl_guardrails.py](backend/app/guardrails/nl_guardrails.py))
- Rejects empty questions, control characters, and inputs exceeding `MAX_QUESTION_LENGTH` (`500` chars).
- Screens out prompt-injection phrases (`ignore previous instructions`, `bypass guardrails`, `jailbreak`).
- Blocks destructive SQL intent (`DROP TABLE`, `DELETE FROM`, `TRUNCATE`, `INTO OUTFILE`) and metadata probing (`information_schema`, `mysql.user`, `@@version`, `database password`).

### 2. SQL AST & Token Guardrails ([sql_guardrails.py](backend/app/guardrails/sql_guardrails.py))
- **`SELECT` / `WITH` Only (`sql_select_or_with_only`):** Uses `sqlparse` to verify the statement starts with `SELECT` or `WITH` and evaluates to `SELECT`. Blocks all DDL/DML/Admin keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `REPLACE`, `GRANT`, `REVOKE`, `SET`, `CALL`, `EXECUTE`, `PREPARE`, `LOAD`, `OUTFILE`, `DUMPFILE`, `LOCK`, `UNLOCK`).
- **Row-Locking Block (`sql_row_locking`):** Rejects `FOR UPDATE`, `FOR SHARE`, and `LOCK IN SHARE MODE`.
- **Single-Statement & Anti-Evasion:** Rejects stacked queries (`;`), SQL comments (`--`, `/* */`, `#`), hex literals (`0x...`), system variables (`@@...`), and timing/system functions (`SLEEP()`, `BENCHMARK()`, `LOAD_FILE()`, `USER()`, `VERSION()`).
- **Strict Table Allowlist:** Recursively extracts table references across `FROM`, `JOIN`, subqueries, and CTEs; allows only `branch`, `customer_information`, `customer_onboarding`, and `transaction`. Blocks `information_schema`, `mysql`, `performance_schema`, and `sys`.
- **Automatic Row Cap & PII Masking:** Injects or caps `LIMIT <= DB_MAX_ROWS` (`100`) and automatically masks `email` (`c***@example.com`) and `phone` (`***-***-0102`) in returned rows.

### 3. MySQL Privilege & Session Guardrails ([schema.sql](database/schema.sql), [connection.py](backend/app/db/connection.py))
- Dedicated runtime MySQL user `analyst_readonly` granted **`SELECT` only** on the 4 approved tables.
- Every pooled connection executes `SET SESSION TRANSACTION READ ONLY` and `SET SESSION max_execution_time = 5000` before running the query.
- Cursor fetches via `fetchmany(max_rows + 1)` to bound memory usage and detect truncation.

---

## High-Traffic Architecture: Celery & Multi-Threading

The backend is built to handle concurrent analytical traffic without blocking the FastAPI event loop:

### 1. Non-Blocking FastAPI + Bounded Multi-Threading ([concurrency.py](backend/app/services/concurrency.py), [routes.py](backend/app/api/routes.py))
- `POST /api/ask`, `POST /api/ask/async`, and `GET /api/schema` are `async def` endpoints that offload blocking NL-to-SQL and MySQL I/O onto a bounded `ThreadPoolManager` (`ThreadPoolExecutor(max_workers=WORKER_THREADS)`, default `8`).
- `MySQLReadOnlyExecutor.get_table_row_counts()` queries row counts for all 4 tables **concurrently across worker threads** using `ThreadPoolExecutor(max_workers=4)` and a thread-safe `MySQLConnectionPool` (`DB_POOL_SIZE=10`).
- Shared state (`AnalystService._audit_log`, singleton initialization, in-memory job records) is synchronized with `threading.Lock`.

### 2. Celery Distributed Worker Queue ([celery_app.py](backend/app/workers/celery_app.py), [tasks.py](backend/app/workers/tasks.py))
- When `EXECUTION_MODE=celery`, queries can run synchronously via Celery (`async_res.get(timeout=CELERY_TASK_WAIT_TIMEOUT_S)`) or asynchronously via **`POST /api/ask/async`** (`202 Accepted`) + **`GET /api/jobs/{job_id}`**.
- Configured for heavy-traffic reliability:
  - `task_acks_late=True` and `task_reject_on_worker_lost=True` (prevents lost work on worker crash)
  - `worker_prefetch_multiplier=1` (fair load distribution across workers)
  - `task_soft_time_limit=20` / `task_time_limit=30`
  - Multi-threaded worker pool (`--pool=threads --concurrency=8`)
  - Automatic single retry on transient `DatabaseExecutionError`
- **Graceful Degradation:** If `EXECUTION_MODE=celery` is configured while Redis is temporarily unreachable, `AnalystService` falls back seamlessly to the in-process multi-threaded `ThreadPoolManager`.

---

## Idempotency Architecture

Implemented in [idempotency.py](backend/app/services/idempotency.py) using the standard **`Idempotency-Key`** HTTP request header and canonical SHA-256 request fingerprinting (`question` + `conversation_history`):

| Idempotency Case | Behavior | HTTP Status & Headers |
| --- | --- | --- |
| **First Request** | Acquires leader lock (`in_progress`), executes pipeline, caches outcome with TTL (`IDEMPOTENCY_TTL_SECONDS=300`), wakes any waiting duplicates. | `200 OK` / `202 Accepted`<br/>`X-Idempotency-Status: fresh` |
| **Exact Replay** | Same `Idempotency-Key` + same payload after completion returns the cached `AnalyticsResponse` (or cached `400`/`403` client error) without hitting MySQL. | `200 OK` (or cached `400`/`403`)<br/>`X-Idempotency-Status: replayed` |
| **Concurrent Duplicate (Single-Flight Coalescing)** | Multiple identical requests arriving simultaneously wait on the leader's `threading.Event` (or Redis poll) and share **one** DB execution. | `200 OK`<br/>`X-Idempotency-Status: coalesced` |
| **Key Reuse With Different Payload** | Same `Idempotency-Key` sent with a different question or conversation history is rejected immediately. | `409 Conflict`<br/>`IdempotencyConflict` |
| **In-Flight Timeout** | Concurrent duplicate whose leader exceeds `wait_timeout_s` receives a safe retry signal. | `409 Conflict` + `Retry-After: 1` |
| **Transient Failure (`503` / `500`)** | Releases the idempotency lock so retrying with the exact same `Idempotency-Key` executes cleanly once the DB recovers. | `503 Service Unavailable` (retryable) |

### Storage Backends & Frontend Integration
- **`InMemoryIdempotencyStore`:** Thread-safe (`threading.Lock` + `threading.Event`), TTL + bounded LRU eviction (`max_entries=2000`), ideal for single-node multi-threaded deployments.
- **`RedisIdempotencyStore`:** Distributed across multiple FastAPI/Celery instances using atomic `SET ... NX EX` when `REDIS_URL` is configured.
- **Frontend Retry Preservation:** [client.ts](frontend/src/api/client.ts) generates a UUID `Idempotency-Key` per user query, and [App.tsx](frontend/src/App.tsx) reuses the exact same `Idempotency-Key` when the user clicks **Retry Query**.

---

## Frontend Capabilities

- **Clean Chat Workspace** ([App.tsx](frontend/src/App.tsx), [Sidebar.tsx](frontend/src/components/Sidebar.tsx)): Displays live MySQL connection status (`READ-ONLY`), active database guardrails, recent audit trail, and an interactive **Guardrail Inspector** modal ([GuardrailInspectorModal.tsx](frontend/src/components/GuardrailInspectorModal.tsx)) — without exposing raw table schemas in the UI.
- **Interactive & Downloadable KPI Cards** ([KpiCards.tsx](frontend/src/components/KpiCards.tsx)): Click any KPI card to inspect raw metrics; copy KPIs (PNG/text) or download as **PNG** / **CSV**.
- **Interactive & Downloadable Charts** ([DataChart.tsx](frontend/src/components/DataChart.tsx)): Switch live between **Bar Chart** and **Line Chart** (single- or multi-series), toggle series via legend pills, hover for crosshair tooltips, click data points/bars to pin values, copy chart PNG/SVG, and download **PNG** / **SVG**.
- **Sortable & Exportable Tables** ([AnswerCard.tsx](frontend/src/components/AnswerCard.tsx)): Click any column header to sort ascending/descending; **Copy Answer**, **Copy CSV**, **Copy JSON**, **Download CSV**, plus collapsible verified SQL and guardrail check trail.

---

## API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | API readiness, MySQL read-only status, `execution_mode`, and `worker_threads`. |
| `GET` | `/api/schema` | Allowed table metadata, foreign keys, and active guardrail policies. |
| `GET` | `/api/suggestions` | Curated starter business questions. |
| `POST` | `/api/ask` | Execute natural-language query with `Idempotency-Key` support (`200`, `400`, `403`, `409`, `422`, `503`). |
| `POST` | `/api/ask/async` | Queue analytics job onto Celery or thread pool (`202 Accepted` with `job_id`). |
| `GET` | `/api/jobs/{job_id}` | Poll asynchronous job status (`queued`, `processing`, `completed`, `blocked`, `invalid_question`, `failed`). |
| `POST` | `/api/guardrails/check` | Dry-run NL and SQL guardrails without touching MySQL. |
| `GET` | `/api/audit` | Recent query and guardrail evaluation audit log. |

---

## Project Structure

```text
├── README.md                           # Architecture & feature overview
├── SETUP.md                            # Full local & production setup guide
├── database/
│   ├── schema.sql                      # MySQL DDL: 4 tables, FKs, CHECK constraints & analyst_readonly grants
│   ├── seed.sql                        # 3 logically distinct datasets (8 branches, 64 customers, 64 onboardings, 90 tx)
│   └── datasets/                       # Standalone CSV snapshots + dataset engineering expectations
├── backend/
│   ├── requirements.txt                # FastAPI, Pydantic, MySQL, sqlparse, Celery, Redis, pytest
│   ├── .env.example                    # Environment variables template
│   ├── setup_env.ps1 / setup_env.sh    # Virtual environment creation helpers
│   ├── app/
│   │   ├── main.py                     # FastAPI app, CORS, global validation/error handlers
│   │   ├── config.py                   # Pydantic Settings
│   │   ├── api/routes.py               # REST endpoints (/api/ask, /api/ask/async, /api/jobs, etc.)
│   │   ├── schemas/analytics.py        # Strict Pydantic v2 API & KPI schemas
│   │   ├── guardrails/
│   │   │   ├── nl_guardrails.py        # Prompt-injection & destructive-intent guardrails
│   │   │   └── sql_guardrails.py       # sqlparse SELECT/WITH AST checks, table allowlist, LIMIT & PII mask
│   │   ├── db/
│   │   │   ├── connection.py           # Pooled MySQL executor (READ ONLY session, timeout, parallel counts)
│   │   │   └── seed_runner.py          # CLI helper to apply schema.sql & seed.sql
│   │   ├── services/
│   │   │   ├── nl_to_sql.py            # Hybrid semantic planner + optional OpenAI/Gemini SQL generator
│   │   │   ├── answer_synthesizer.py   # Grounded narrative, KPI metrics & Bar/Line chart specs
│   │   │   ├── idempotency.py          # In-memory & Redis idempotency store with single-flight coalescing
│   │   │   ├── concurrency.py          # Bounded ThreadPoolManager & local async job tracker
│   │   │   └── analyst_service.py      # Orchestrator for guardrails, idempotency, Celery/threads & audit
│   │   └── workers/
│   │       ├── celery_app.py           # Celery app configuration
│   │       └── tasks.py                # Celery analytics task
│   └── tests/
│       ├── test_guardrails.py
│       ├── test_api.py
│       ├── test_concurrency_and_idempotency.py
│       └── test_datasets_integrity.py
└── frontend/
    ├── package.json
    ├── vite.config.ts                  # Port 5173 + /api proxy to 127.0.0.1:8000
    └── src/
        ├── App.tsx                     # Conversational UI, retry & error handling
        ├── api/client.ts               # Typed API client with Idempotency-Key header
        ├── types/analytics.ts          # TypeScript interfaces aligned with Pydantic
        ├── utils/exportUtils.ts        # Clipboard, CSV, SVG & 2x HiDPI PNG canvas exporters
        └── components/
            ├── Sidebar.tsx             # DB status, active guardrails, audit trail & tester trigger
            ├── AnswerCard.tsx          # Answer, view switcher, SQL/guardrail drawers & sortable table
            ├── KpiCards.tsx            # Interactive & downloadable KPI cards
            ├── DataChart.tsx           # Interactive & downloadable Bar/Line SVG charts
            └── GuardrailInspectorModal.tsx
```

---

## Testing & Verification

Run all backend unit, API, concurrency/idempotency, and dataset-integrity tests:

```powershell
cd backend
.\boit_global_env\Scripts\python.exe -m pytest -v
```

Verify frontend TypeScript compilation and production bundle:

```powershell
cd frontend
npm run build
```

For full setup instructions (Python venv, MySQL import, Redis, Celery worker, and dev servers), see [SETUP.md](SETUP.md).
