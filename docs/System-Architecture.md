# PaySplit — System Architecture & Technical Specification

## 1. Architecture overview

```text
 Web client (React)       Mobile client
         |                     |
         +----------+----------+
                    |
               HTTPS / REST
                    |
             FastAPI application
                    |
   +----------------+----------------------+
   |                |                      |
 Auth & KYC     Split engine          Query/API services
   |                |                      |
 Provider ports  Ledger service       Dashboard/history
   |                |
   +--------+-------+
            |
      PostgreSQL
            |
 Scheduler / worker
            |
 Provider adapters
  - KYC provider (Nigeria adapter)
  - Payment provider sandbox
            |
 Signed webhooks + reconciliation
```

## 2. Selected stack

- Frontend: React + Vite (this Full-Stack repo's client; the native mobile app is the separate Mobile Engineer track reusing the same API — Scope §7, `PRD.md` §5)
- Styling: Tailwind CSS
- Backend: Python + FastAPI
- Database: PostgreSQL
- ORM: SQLAlchemy
- Migrations: Alembic
- Authentication (frozen v1.1): Argon2 password hashing; 15-minute JWT access tokens (Bearer) + rotating refresh tokens hashed in the `sessions` table (`httpOnly`/`Secure`/`SameSite=Lax` cookie on web). OTP login is in assessment scope (Scope §4), sequenced after the email/password core.
- Scheduler: APScheduler in-process (MVP, single backend instance; the unique user+pay-cycle constraint still prevents duplicate executions if scaled out). A transactional outbox/worker queue is P1.
- Rate limiting: SlowAPI on sensitive endpoints (login, reset, KYC start)
- Statements: CSV in core MVP; PDF generation is required for a complete submission (Scope §6), delivered after the CSV core
- Nigeria KYC sandbox: Dojah is the selected option; the current adapter is only a scaffold and does not call the provider.
- Payment sandbox: HePaid test integration is implemented for NGN virtual accounts and payouts; verify current sandbox capabilities and credentials.
- Email: Brevo (verified sender address; no custom domain required on the free tier)
- Tests: Pytest
- API contract: OpenAPI
- Frontend hosting: Vercel
- Backend hosting: Render
- Database hosting: Neon or Supabase PostgreSQL
- Error tracking: Sentry

Provider capabilities, pricing/free tiers, regional eligibility and sandbox terms must be checked before implementation. A sandbox integration must not be represented as a production payment rail.

## 3. Architectural principles

1. Keep the split engine, ledger and scheduler independent of vendor SDKs.
2. Put each third-party integration behind a small adapter/port.
3. Normalize provider responses into internal statuses and records.
4. Use database transactions for financial state changes.
5. Use idempotency keys for execution and provider operations.
6. Treat webhooks as untrusted until signature/authenticity is verified.
7. Reconcile internal state against provider records.
8. Store money as integer minor units with explicit currency.
9. Make posted ledger entries immutable.
10. Do not assume salary is automatically deposited into PaySplit; the initial implementation may use a provider-supported sandbox pay-in or a clearly labeled simulated income event.

## 4. Backend modules

```text
backend/app/
  api/             # HTTP routes and dependency wiring
  models/          # SQLAlchemy ORM models
  schemas/         # Pydantic request/response models
  services/        # use cases and business orchestration
  integrations/    # provider ports and adapters
  security/        # authentication, authorization, hashing
  scheduler/       # recurring pay-cycle jobs
  webhooks/        # provider callback endpoints
  utils/           # shared helpers
  config.py
  database.py
  main.py
```

### Core services
- AuthService
- KycService
- BeneficiaryService
- WalletService
- SplitRuleService
- SplitCalculationService
- SplitExecutionService
- LedgerService
- PaymentOrchestrationService
- ReconciliationService
- NotificationService
- StatementService
- AuditService

## 5. Provider abstraction

### VerificationProvider
- `start_verification(user, region)`
- `get_verification_status(provider_reference)`
- `verify_webhook(headers, body)`
- `normalize_status(provider_payload)`

### PaymentProvider
- `create_payin(...)` where supported by the chosen provider
- `create_transfer(...)` where supported by the chosen provider
- `get_transaction_status(provider_reference)`
- `verify_webhook(headers, body)`
- `normalize_status(provider_payload)`

A region router selects the appropriate KYC adapter from the user's `country_code` (Scope Appendix B). The core engine must not import a specific provider SDK. Confirm that the selected payment provider supports the exact sandbox pay-in and transfer workflows required; do not infer support from a product name alone.

Normalized status mapping (Scope Appendix B): providers normalize to `pending | in_review | approved | rejected` for verification and `pending | success | failed | retrying` for transfers. Internally, verification adds `not_started` (no session) and `requires_action` (e.g. liveness outstanding) — these never come from a provider payload; `retrying` is a transaction-display state over payment attempts, not a provider status. Adapters must map into the provider subset; the application layers the internal extras on top.

Provider verification gate (v1.1): each selected sandbox (Dojah KYC, HePaid payments, Brevo email) must pass a recorded capability check against `Tool-Choices.md`'s checklist — test-mode flows, webhook signatures and credentials. HePaid has a test-mode adapter; verify the account-specific flows before relying on it in a demo. The Dojah adapter is currently a scaffold, so KYC must not be presented as a working Dojah integration until provider calls, callback verification and status normalization are implemented and checked. If a provider cannot support a required flow, document the limitation and use only an explicitly labeled simulated path; no fake adapter may masquerade as provider success. Test doubles are permitted **in automated tests only**.

## 6. Money and allocation engine

- Store NGN values in kobo as integers.
- Use explicit currency codes.
- Percentage calculations use integer basis points on the **gross** income amount, rounded **down** to whole minor units (frozen policy, `PRD.md` §7A).
- Deterministic priority order (frozen): `priority` ASC, `created_at` ASC, `id` ASC.
- Validate all active rules before execution.
- Reject invalid over-allocation.
- Preserve the remainder in the user's available balance unless explicitly assigned.
- Represent partial execution and failures explicitly.
- Do not mutate balances directly; post balanced ledger journals.

## 7. Ledger model

Use a journal-and-entries model:
- `ledger_journals`: one balanced accounting event, linked to an execution or transaction.
- `ledger_entries`: immutable debit/credit lines belonging to a journal.
- `accounts`: internal financial accounts (user available balance, savings, clearing, provider payable, etc.).

For every posted journal: total debits must equal total credits in the same currency. Correct mistakes with reversing journals, not editing posted entries.

## 8. Execution lifecycle

```text
PREVIEW (stateless; creates no records)
  |
CREATE EXECUTION (draft, inside the creation transaction)
  |
VALIDATE (KYC for any disbursement, funds, rules, cycle key,
          expected-totals guard for manual runs)
  |
CALCULATE (server-side; must match the confirmed preview)
  |
COMMIT + DRAFT JOURNALS (wallet journals post immediately)
  |
SUBMIT PROVIDER OPERATIONS (one deterministic provider key per allocation)
  |
PER-ALLOCATION SETTLE: POST journal on confirmation / VOID draft on failure
  |
PENDING / PARTIAL / SUCCESS / FAILED (aggregation in Database-Design §3A)
  |
WEBHOOK + RECONCILIATION
  |
FINAL STATUS + NOTIFICATIONS
```

A scheduler and manual trigger must call the same application service. Enforce a unique execution key for user + pay cycle. MVP scheduling is APScheduler inside the backend process (single instance), checking daily per user in their stored `timezone`: when the user's `pay_day` anchor cycle has a matching recorded income event (by its `pay_cycle_key`) and no execution yet, it runs that event through the same service; if no income event exists it skips and sends an `income_missing` notification — salary is never assumed deposited. Missed-run handling (Scope §5): the daily scan and startup scan backfill a missed **current** cycle; a stale past cycle is never auto-executed (surfaced as missed via notification/audit, manually runnable only while it is the latest unexecuted cycle — `PRD.md` rule 13). The unique constraint makes a duplicate start harmless if the backend is ever scaled out. A transactional outbox/worker queue for provider dispatch is P1 — until then, provider submission happens in the same request/job flow and every attempt is recorded in `payment_attempts` for safe retry. Retries follow `PRD.md` rule 9: check provider status for the previous attempt first, resubmit only on definitive failure, always with the allocation's deterministic provider idempotency key.

Status state machines (frozen v1.1; `transactions` is a projection, updated in the same transaction as its source rows):
- Execution: `draft → pending → partial | success | failed` (`draft` is internal to the creation transaction, not a client-visible resting state; aggregation rule in `Database-Design.md` §3A)
- Allocation: `pending → success | failed`
- Payment attempt: `pending → success | failed`
- Transaction (display): `pending | success | failed | retrying`
Money source of truth is the ledger; provider-outcome source of truth is `payment_attempts` (settled by signed webhooks + reconciliation). Reconciliation (Scope §5) periodically compares each non-terminal/failed attempt against the provider's record (`get_transaction_status`); a mismatch is *surfaced* — in-app notification + audit log + the transaction stays `pending` with the mismatch visible in its detail — never silently overwritten. Attempts carry `provider_status` (last observed) and `reconciled_at` (`Database-Design.md` §3).

## 9. Suggested deployment

- React/Vite static frontend on Vercel.
- FastAPI service on Render (free tier). Free-only constraint (Scope §9: no paid subscriptions required): a sleeping free instance would skip cycles, so the deployment keeps it awake with a free external cron (e.g. cron-job.org or a scheduled GitHub Action) pinging `/health` more often than the spin-down interval, and the same cron can call the secret-guarded internal scheduler tick (`POST /api/v1/internal/scheduler/tick`, header `X-Scheduler-Secret`, never a public/user route — `Security.md` §6). No paid instance is required; local Docker is always-on by construction.
- Managed PostgreSQL on Neon or Supabase.
- Environment secrets stored in hosting secret configuration, never committed.
- Run migrations as a controlled deployment step.
- Add an unversioned root `/health` endpoint (outside `/api/v1`) and structured logs.
- Free-tier spin-down (e.g. Render free) can delay or skip a cycle: keep the deployed instance awake with the free external-cron wake/tick described above, within the free-only constraint (Scope §9; see `Tool-Choices.md` trade-offs).
- Configure provider webhook URLs and verify signatures.

## 10. Delivery phases

1. Foundation: repository, environment, config, health check and CI.
2. Data: PostgreSQL schema, SQLAlchemy models and Alembic migrations.
3. Identity: registration, login, sessions and authorization.
4. KYC: provider adapter, callbacks and gating.
5. Core records: wallets, beneficiaries, income events and split rules.
6. Financial core: calculation engine, ledger and tests.
7. Execution: manual run, scheduler, provider sandbox transfers, idempotency.
8. Operations: webhooks, reconciliation, notifications and statements.
9. Frontend (responsive web): onboarding, dashboard, rules, history and settings. (Native mobile is the separate Mobile track against the same API.)
10. Hardening: security review, failure tests, accessibility and deployment.

Phases 1–8 and the responsive-web parts of phase 9 constitute the MVP (`PRD.md` §11 acceptance flow). PDF statements, OTP and data export remain required for a complete submission (Scope §6) and are sequenced after the core flows — they are not P1/out-of-scope; the outbox/worker queue is P1, and the native mobile app belongs to the separate Mobile track, not this repo.

## 11. Repository structure

```text
paysplit/
├── frontend/                  # responsive web client (this repo); native mobile is a separate track
│   ├── public/
│   ├── src/
│   └── package.json
├── backend/
│   ├── app/
│   ├── migrations/
│   ├── tests/
│   └── requirements.txt
├── database/
│   ├── schema.sql             # local bootstrap; Alembic (backend/migrations) owns schema evolution
│   └── seed.sql
├── docs/
├── .env.example
├── .gitignore
├── README.md
└── docker-compose.yml
```
