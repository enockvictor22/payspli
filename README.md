# PaySplit

**PaySplit** is a full-stack fintech web application that automatically routes a user's incoming salary into multiple destinations — internal savings wallets and external beneficiary payouts — according to user-defined priority rules, backed by an integer minor-unit double-entry ledger, real sandbox integrations, and auditable transaction records.

## Live Links

- **Live Web App:** _Add your deployed Vercel URL here before submission_
- **Live API OpenAPI Docs:** _Add `<your-render-backend-url>/docs` here before submission_
- **Demo Video (3–5 min):** _Add your Loom / YouTube / Drive link here before submission_
- **Tool-Choice Writeup:** [`docs/Tool-Choices.md`](docs/Tool-Choices.md)

---

## Product Example

Monthly salary received into a user's dedicated collection account: **₦600,000** (`60,000,000` kobo):
- Tithe: `10%` (`1,000` bps) → **₦60,000**
- Mother (Beneficiary): fixed → **₦100,000**
- Brother (Beneficiary): fixed → **₦50,000**
- Savings Wallet: fixed → **₦200,000**
- Unallocated remainder kept in available balance → **₦190,000**

All monetary amounts are stored and calculated in **integer minor units** (kobo for NGN) — never floating point.

---

## Architecture & Engineering Approach

### Core Financial Correctness
- **Deterministic Split Engine (`backend/app/services/split_calculation.py`)**: Pure, database-free planner ordering rules by `(priority ASC, created_at ASC, rule_id ASC)`. Fixed rules and gross-income percentage rules (integer basis points, rounded down) compose cleanly; over-allocation and insufficient funds are rejected before any money moves; unallocated remainder stays in the user's available balance.
- **Double-Entry Ledger (`backend/app/services/ledger_service.py`)**: Every movement creates a balanced journal (`SUM(debits) == SUM(credits)`). Account balances are derived from posted entries rather than mutated in place. Beneficiary payouts start as `draft` journals (visible as `pending_outgoing_minor`), transition to `posted` only on confirmed settlement, `void` on definitive failure, or `reversed` with compensating entries on provider reversal.
- **Idempotency, Retries & Reconciliation (`execution_service.py`, `reconciliation_service.py`)**:
  - `POST /api/v1/executions` requires a per-user `Idempotency-Key` with request-hash conflict checking (`409`) and a `PLAN_CHANGED` (`409`) confirmed-preview guard.
  - Each beneficiary allocation uses a deterministic provider reference. `POST /api/v1/executions/{id}/retry` acquires a row lock (`FOR UPDATE`), checks provider status first, reuses settled/reversed/pending attempts without duplicate payouts, and supports optional `Idempotency-Key`.
  - Indeterminate provider errors (timeouts, connection drops, `5xx`) stay `pending` rather than prematurely voiding drafts, and are resolved asynchronously by signed webhooks or the reconciliation job.
- **Pay-Cycle Automation (`scheduler_service.py`)**: Unique `(user_id, pay_cycle_key)` constraint guarantees a cycle can never execute twice. A secret-guarded `POST /api/v1/internal/scheduler/tick` endpoint lets a free external cron wake the backend, execute due cycles, and run provider reconciliation.

### Provider-Agnostic Integrations
Third-party providers sit behind clean port interfaces so the split engine, double-entry ledger, and scheduler never import vendor SDKs:
- **Payments (`PaymentProvider` → HePaid Test Adapter)**: Dedicated NGN virtual collection account provisioning (with explicit user consent; BVN/NIN is forwarded for provisioning and never persisted), bank directory lookup, NUBAN account-name resolution, idempotent outbound payouts, and HMAC-signed `HePaid-Signature` webhooks (`virtual_account.credited`, `transfer.succeeded`, `transfer.failed`, `transfer.reversed`).
- **Identity Verification / KYC (`VerificationProvider` + Region Router → Dojah EasyOnboard)**: Hosted Nigeria BVN/NIN + selfie liveness widget with opaque `PS-*` references and HMAC-signed webhook settlement. Unverified users (`tier0_unverified`) can set up rules and wallets, while external disbursement is gated (`403 KYC_REQUIRED`) until KYC is approved (`tier1_verified`).
- **Transactional Email (`backend/app/integrations/email/sender.py`)**: Supports **SMTP** (TLS port 587 / SSL port 465 — ready for ZeptoMail) and **Brevo HTTP API**, dispatching verification, OTP sign-in, password reset, KYC outcome, split completion/failure, and disbursement receipt emails.

### Security & Cross-Cutting Controls
- **Authentication**: Argon2 password hashing, 15-minute JWT Bearer access tokens kept in memory (never `localStorage`), rotating server-hashed refresh tokens in `httpOnly` / `Secure` / configurable `SameSite` cookies, single-use password-reset tokens bound to the user's password hash, email OTP sign-in, and active session management.
- **PII & Secrets**: Payout account details are encrypted at rest (Fernet stretched from `PAYOUT_ENCRYPTION_KEY`) and returned masked (`••••4821`). Production startup fails fast if `JWT_SECRET_KEY` or `PAYOUT_ENCRYPTION_KEY` is weak or placeholder.
- **Abuse Protection & Compliance**: SlowAPI rate limiting on auth, KYC, HePaid, and scheduler endpoints; structured audit log for sensitive actions; downloadable CSV and PDF receipts & statements; user data export (`GET /api/v1/users/me/export`); and health checks (`GET /health`).

### Deliberate v1 Scope Trade-Offs
- **Web Full-Stack Track**: Responsive React + Vite web client + FastAPI backend. Native mobile is a separate track sharing the same OpenAPI contract.
- **Deferred beyond 1-week MVP**: Separate admin back-office portal and wallet-to-salary-account reverse transfers are intentionally out of the initial slice so core financial integrity, ledger correctness, real sandboxes, and security controls are rock solid.

---

## Repository Structure

```text
paysplit/
├── backend/                   # Python + FastAPI API, ledger, split engine, integrations
│   ├── app/
│   │   ├── api/v1/            # REST routes & signed webhooks
│   │   ├── integrations/      # PaymentProvider (HePaid), VerificationProvider (Dojah), Email (SMTP/Brevo)
│   │   ├── models/            # SQLAlchemy models
│   │   ├── schemas/           # Pydantic v2 request/response schemas
│   │   ├── security/          # Argon2, JWT, Fernet encryption, rate limits, signed tokens
│   │   └── services/          # Split engine, double-entry ledger, execution, reconciliation, scheduler
│   ├── migrations/            # Alembic migrations (0001..0005)
│   ├── tests/                 # 69 automated pytest unit & integration tests
│   └── requirements.txt
├── frontend/                  # React 18 + Vite + Tailwind CSS web application
│   ├── src/
│   │   ├── components/        # Reusable UI primitives, status badges, donut chart, setup checklist
│   │   ├── context/           # AuthContext (in-memory access token + refresh bootstrap)
│   │   ├── pages/             # Landing/Auth/OTP, Dashboard, Wallets, Beneficiaries, Split Rules, Transactions, KYC, Settings
│   │   └── services/          # API client with single-flight 401 refresh mutex
│   └── vercel.json
├── database/
│   ├── schema.sql             # PostgreSQL schema matching Alembic head (0005)
│   └── seed.sql               # Non-sensitive sandbox seed data
├── docs/                      # PRD, Architecture, API, Database, Security, Tool-Choices writeup
├── render.yaml                # Render free-tier Blueprint for backend deployment
├── docker-compose.yml         # Local PostgreSQL
└── .env.example               # Environment variable template (placeholders only)
```

---

## Local Setup & Running

### Prerequisites
- Python 3.11+
- Node.js 20+
- PostgreSQL 15+ (or Docker Compose)

### 1. Environment & Database

```bash
cp .env.example .env
docker compose up -d
```

### 2. Backend (FastAPI)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# On a fresh PostgreSQL database:
alembic upgrade head
# (If initialized directly from database/schema.sql via docker-compose, run `alembic stamp head` instead.)

uvicorn app.main:app --reload --port 8000
```

OpenAPI interactive docs are served at `http://localhost:8000/docs` and health check at `http://localhost:8000/health`.

### 3. Frontend (React + Vite)

```bash
cd frontend
npm ci
npm run dev
```

Vite runs at `http://localhost:5173` and proxies `/api` requests to `http://127.0.0.1:8000`.

### 4. Running Tests & Production Build

```bash
# Backend test suite (69 tests — split engine, double-entry ledger, auth, KYC, webhooks, retries, reconciliation, scheduler)
cd backend && pytest -q

# Frontend production build
cd frontend && npm run build
```

---

## Free-Tier Deployment Guide

1. **PostgreSQL (Neon or Supabase free tier)**: Copy the connection string into `DATABASE_URL` (`postgres://` and `postgresql://` are automatically normalized to `postgresql+psycopg://`).
2. **Backend (Render free Web Service via `render.yaml`)**:
   - Root directory: `backend`
   - Build command: `pip install -r requirements.txt`
   - Start command: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Set `ENVIRONMENT=production`, `DATABASE_URL`, `CORS_ORIGINS`, `FRONTEND_BASE_URL`, `COOKIE_SAMESITE=none`, HePaid test keys, Dojah sandbox widget/webhook keys, and SMTP (ZeptoMail) or Brevo credentials.
3. **Frontend (Vercel free tier)**:
   - Root directory: `frontend`
   - Set `VITE_API_BASE_URL` to your Render backend URL (no trailing slash).
4. **External Cron (cron-job.org free tier)**:
   - Ping `GET <backend>/health` every 14 minutes to keep the free instance responsive during evaluation.
   - Trigger `POST <backend>/api/v1/internal/scheduler/tick` daily with header `X-Scheduler-Secret: <SCHEDULER_TICK_SECRET>`.
5. **Provider Webhooks**:
   - HePaid dashboard → `<backend>/api/v1/webhooks/payments/hepaid`
   - Dojah dashboard → `<backend>/api/v1/webhooks/kyc/dojah`

---

## Specification Pack (`docs/`)

1. [`docs/Tool-Choices.md`](docs/Tool-Choices.md) — Required tool-choice writeup & trade-off rationale
2. [`docs/PRD.md`](docs/PRD.md) — Product requirements & acceptance criteria
3. [`docs/System-Architecture.md`](docs/System-Architecture.md) — System architecture, state machines & provider ports
4. [`docs/API-Documentation.md`](docs/API-Documentation.md) — REST API contract & error envelopes
5. [`docs/Database-Design.md`](docs/Database-Design.md) — Relational schema & ledger integrity constraints
6. [`docs/Security.md`](docs/Security.md) — Security, privacy & operational controls
7. [`docs/UX-UI-Specification.md`](docs/UX-UI-Specification.md) — Screens, flows & design tokens
