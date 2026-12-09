# Complete Setup & Deployment Guide

End-to-end instructions to set up and run the **Conversational Analyst** full-stack application locally (Python virtual environment, dependencies, MySQL schema & sample datasets, Redis + Celery multi-threaded workers, FastAPI backend, and React TypeScript frontend).

---

## 1. Prerequisites

Ensure the following tools are installed on your machine:

- **Python** `3.11+` (recommended `3.12` or `3.13` for instant prebuilt wheels; `3.15` is also supported using the `PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` flag below)
- **MySQL Server** `8.0+` (with `mysql` CLI or MySQL Workbench)
- **Node.js** `18+` and **npm** `9+`
- **Redis** `6.2+` *(optional for default `EXECUTION_MODE=threaded`; required when `EXECUTION_MODE=celery` or for distributed idempotency via `REDIS_URL`)*

---

## 2. Python Virtual Environment & Requirements Installation

Navigate to the `backend` folder:

```powershell
cd d:\personal_repo\boit_global_task\backend
```

### Option A: Using Python 3.12 / 3.13 (Recommended if installed)

Check available Python versions on Windows:

```powershell
py -0p
```

Create the virtual environment inside `backend/`:

```powershell
# Using Python 3.12 (or replace with 3.13)
py -3.12 -m venv boit_global_env
```

### Option B: Using Default `python` (including Python 3.15)

```powershell
python -m venv boit_global_env
```

> **Note for Python 3.15:** Set `PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` before installing packages in case `pip` needs to compile any Rust/PyO3 dependency:
> ```powershell
> $env:PYO3_USE_ABI3_FORWARD_COMPATIBILITY = "1"
> ```

### Activate Environment & Install `requirements.txt`

**Windows (PowerShell):**

```powershell
# If PowerShell blocks script activation, run once for the current user:
# Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

.\boit_global_env\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

*(Alternatively, you can run directly without activating: `.\boit_global_env\Scripts\python.exe -m pip install -r requirements.txt`.)*

**macOS / Linux:**

```bash
python3 -m venv boit_global_env
source boit_global_env/bin/activate
python -m pip install --upgrade pip
export PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1
python -m pip install -r requirements.txt
```

---

## 3. Configure Backend Environment Variables (`.env`)

Copy the example environment file if you do not already have `backend/.env`:

```powershell
copy .env.example .env
```

Review and update `backend/.env`:

```env
APP_NAME=Conversational Analyst API
APP_ENV=development
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000

# MySQL Read-Only Runtime Connection (Guardrail Layer)
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=conversational_analyst
MYSQL_USER=analyst_readonly
MYSQL_PASSWORD=AnalystReadOnly_2026!

# Admin Credentials (ONLY used by `python -m app.db.seed_runner`)
MYSQL_ADMIN_USER=root
MYSQL_ADMIN_PASSWORD=your_mysql_root_password

# Database Guardrail Limits
DB_MAX_ROWS=100
DB_QUERY_TIMEOUT_MS=5000
DB_POOL_SIZE=10
MASK_PII_FIELDS=true
MAX_QUESTION_LENGTH=500

# Heavy Traffic, Multi-Threading, Celery & Idempotency
# Use "threaded" for local in-process ThreadPoolExecutor, or "celery" with Redis running
EXECUTION_MODE=threaded
WORKER_THREADS=8
CELERY_BROKER_URL=redis://127.0.0.1:6379/0
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/1
CELERY_TASK_WAIT_TIMEOUT_S=15.0
IDEMPOTENCY_TTL_SECONDS=300
REDIS_URL=

# Optional LLM Provider ("none" | "openai" | "gemini")
LLM_PROVIDER=none
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.0-flash
```

- Keep `LLM_PROVIDER=none` to use the built-in deterministic NL-to-SQL planner (no external API keys required).
- To enable Gemini or OpenAI SQL generation (still gated by all `SELECT`/`WITH` guardrails), set `LLM_PROVIDER=gemini` (with `GEMINI_API_KEY`) or `LLM_PROVIDER=openai` (with `OPENAI_API_KEY`).

---

## 4. MySQL Database Setup & Importing Schema / Seed Data

Ensure the MySQL Server service is running on port `3306`.

### Option A: Import Using MySQL CLI (Recommended)

From the project root `d:\personal_repo\boit_global_task`:

**Windows (PowerShell):**

```powershell
Get-Content .\database\schema.sql | mysql -u root -p
Get-Content .\database\seed.sql   | mysql -u root -p
```

**Windows (CMD) / Linux / macOS:**

```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
```

### Option B: Import Using Python Seed Runner

Make sure `MYSQL_ADMIN_USER` and `MYSQL_ADMIN_PASSWORD` are set in `backend/.env`, then run from `backend/`:

```powershell
.\boit_global_env\Scripts\python.exe -m app.db.seed_runner
```

### Verify MySQL Tables & Read-Only User

Connect to MySQL and confirm all 4 tables, foreign keys, and row counts are present:

```sql
USE conversational_analyst;
SHOW TABLES;
-- Expected: branch, customer_information, customer_onboarding, transaction

SELECT 'branch' AS tbl, COUNT(*) AS cnt FROM branch
UNION ALL
SELECT 'customer_information', COUNT(*) FROM customer_information
UNION ALL
SELECT 'customer_onboarding', COUNT(*) FROM customer_onboarding
UNION ALL
SELECT 'transaction', COUNT(*) FROM `transaction`;
-- Expected counts: branch=8, customer_information=64, customer_onboarding=64, transaction=90

SHOW GRANTS FOR 'analyst_readonly'@'localhost';
-- Expected: SELECT only on the 4 approved tables
```

*(Standalone CSV copies of all 3 logically distinct banking datasets are also available in `database/datasets/`.)*

---

## 5. Redis & Celery Worker Setup (For Heavy-Traffic Mode)

If you keep `EXECUTION_MODE=threaded` in `backend/.env`, FastAPI handles concurrent traffic using its bounded `ThreadPoolExecutor` (`WORKER_THREADS=8`) and thread-safe in-memory idempotency store — **no Redis required**.

To enable **distributed Celery workers** and **Redis-backed idempotency**:

### Step 5.1: Start Redis on Port `6379`

- **Docker (Windows/macOS/Linux):**
  ```powershell
  docker run -d --name analyst-redis -p 6379:6379 redis:7-alpine
  ```
- **Windows (WSL2 Ubuntu):**
  ```bash
  sudo apt-get update && sudo apt-get install -y redis-server
  sudo service redis-server start
  redis-cli ping   # Expected: PONG
  ```
- **macOS (Homebrew):**
  ```bash
  brew install redis
  brew services start redis
  redis-cli ping   # Expected: PONG
  ```

### Step 5.2: Enable Celery & Redis in `backend/.env`

```env
EXECUTION_MODE=celery
REDIS_URL=redis://127.0.0.1:6379/2
CELERY_BROKER_URL=redis://127.0.0.1:6379/0
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/1
```

### Step 5.3: Start the Multi-Threaded Celery Worker

From `d:\personal_repo\boit_global_task\backend`:

```powershell
.\boit_global_env\Scripts\python.exe -m celery -A app.workers.celery_app worker --pool=threads --concurrency=8 --loglevel=info
```

---

## 6. Start the FastAPI Backend Server

From `d:\personal_repo\boit_global_task\backend`:

```powershell
.\boit_global_env\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Verify backend endpoints in your browser or PowerShell:

- **Health check:** `http://127.0.0.1:8000/api/health`
- **Interactive Swagger UI:** `http://127.0.0.1:8000/docs`

Expected `/api/health` response when MySQL is running:

```json
{
  "status": "ok",
  "database_connected": true,
  "read_only_mode": true,
  "database_name": "conversational_analyst",
  "llm_provider": "none",
  "execution_mode": "threaded",
  "worker_threads": 8,
  "detail": null
}
```

---

## 7. Setup & Start the React Frontend

Open a new terminal in `d:\personal_repo\boit_global_task\frontend`:

```powershell
cd d:\personal_repo\boit_global_task\frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser. Vite automatically proxies all `/api/*` requests to `http://127.0.0.1:8000` (configured in `frontend/vite.config.ts`).

To create a production build and verify TypeScript compilation:

```powershell
npm run build
```

---

## 8. Run Backend Tests

From `d:\personal_repo\boit_global_task\backend`:

```powershell
.\boit_global_env\Scripts\python.exe -m pytest -v
```

Test suites included:
- `tests/test_guardrails.py` — NL prompt injection, `SELECT` / `WITH` restriction, DDL/DML/row-locking blocks, table allowlist, `LIMIT` capping, PII masking.
- `tests/test_api.py` — FastAPI routes, Pydantic schema validation, core business questions, invalid question handling (`400`).
- `tests/test_concurrency_and_idempotency.py` — Idempotent replays, `409` conflicts, 8-thread concurrent coalescing, transient failure key release, async job queue polling.
- `tests/test_datasets_integrity.py` — Foreign key, temporal ordering, and numeric constraint validation across the sample banking datasets.

---

## 9. Troubleshooting

| Issue | Resolution |
| --- | --- |
| `uvicorn : The term 'uvicorn' is not recognized` | Activate your venv (`.\boit_global_env\Scripts\Activate.ps1`) or invoke via `.\boit_global_env\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`. |
| `pydantic-core` fails building Rust wheel on Python 3.15 | Set `$env:PYO3_USE_ABI3_FORWARD_COMPATIBILITY = "1"` before `pip install -r requirements.txt`, or create the venv using Python 3.12/3.13 (`py -3.12 -m venv boit_global_env`). |
| `Unable to connect to MySQL` (`503` or `degraded` health) | Ensure MySQL is running on `127.0.0.1:3306`, run `database/schema.sql` & `database/seed.sql`, and check `MYSQL_USER` / `MYSQL_PASSWORD` in `backend/.env`. |
| Port `8000` already in use | Check with `Get-NetTCPConnection -LocalPort 8000`, or run Uvicorn on `--port 8001` and update `target` in `frontend/vite.config.ts`. |
| Frontend cannot reach backend | Ensure FastAPI is running on `127.0.0.1:8000` before running `npm run dev` on port `5173`. |
