# PaySplit — Product & Engineering Documentation

**Version:** 1.1  
**Prepared:** 8 December 2026; decisions frozen 9 December 2026  
**Product:** PaySplit — fintech salary-splitter

This pack separates the PaySplit product and engineering specification into practical documents:

1. `PRD.md` — product requirements and acceptance criteria
2. `UX-UI-Specification.md` — screens, wireframes, interaction flows and design system
3. `System-Architecture.md` — architecture, components, integrations and delivery plan
4. `API-Documentation.md` — proposed REST API contract
5. `Database-Design.md` — relational data model and integrity rules
6. `Tool-Choices.md` — selected stack and rationale
7. `Security.md` — security, privacy and operational controls

## Important assessment constraints

- PaySplit is a sandbox project. **No real money must move.**
- The assessment scope expects real provider sandbox integrations rather than mocked integrations. Test doubles are permitted in automated tests only, never presented as a working provider integration (`docs/System-Architecture.md` §5 provider gate).
- KYC is required before disbursement. Users may configure rules before KYC approval.
- This repo's client is the responsive web app (Full-Stack track); the native mobile app is the separate Mobile Engineer track sharing the same API (Scope §7).
- Payments use the HePaid test integration; verify its current sandbox credentials, pay-in/transfer flows and webhook setup against the `docs/Tool-Choices.md` checklist. The Dojah KYC adapter is currently a scaffold that creates a pending reference and does not call Dojah, so KYC is not yet a working provider integration.
- Talent Nation provides a canonical OpenAPI contract (and reference sandbox; hosting vs spec-only is still open, Scope §14) — it is the single source of truth for API compatibility (Scope §8). This pack's API document is the candidate-built backend's proposed contract and must be reconciled with the canonical contract before client integration is frozen (`docs/API-Documentation.md` precedence procedure).
- Free tools only — no paid subscriptions required (Scope §9). The deployed backend therefore stays on a free tier kept awake for scheduler demonstration by a free external cron wake/tick ping (see `docs/System-Architecture.md` §9). Provider terms and availability must be checked at implementation time (Phase-0 gate, `docs/Tool-Choices.md`).
- **Track assumption:** this repository targets the **Full-Stack** track (Scope §7/§10: web + backend end to end, 5–7 days). The native mobile app is the separate Mobile Engineer deliverable against the same API and is not in this repo. Per-role instruction sheets (Scope §14, still to follow) may adjust depth — they supersede this pack's scope tags where they conflict.

## Decisions frozen in v1.1

- **Allocation algorithm** (`PRD.md` §7A): priority ASC (ties: `created_at`, `id`); percentages on gross income in integer basis points, rounded down; over-allocation rejected at preview/execution; remainder stays in the available balance.
- **Auth** (`API-Documentation.md` §2): email/password (Argon2), 15-minute JWT Bearer access tokens, rotating refresh tokens hashed in `sessions` (`httpOnly` cookie on web). OTP is in assessment scope, sequenced after the password core.
- **State machines** (`System-Architecture.md` §8): executions `draft → pending → partial|success|failed`; `transactions` is a projection, never a source of truth.
- **Scheduler**: APScheduler in-process on one backend instance (unique user+pay-cycle constraint prevents duplicates), kept awake on free hosting by a free external cron wake/tick; it executes a cycle only when a matching income event exists, else skips and notifies, and backfills missed *current* cycles only. Outbox/worker queue is P1; PDF statements and data export are required for a complete submission (Scope §6) after core flows; native mobile is a separate track.
- **Ledger timing**: split journals start `draft` and post only when their allocation settles (wallet allocations immediately; provider ones on confirmation, `void` on definitive failure). Balances derive from posted journals; drafts show as pending outgoing.
- **Confirmed-plan guard**: manual runs send the preview's expected totals; a changed plan is rejected `PLAN_CHANGED` (409) rather than executing a different split than the one confirmed.
- **Provider retry**: one deterministic provider idempotency key per allocation, reused across attempts; retries check provider status first and resubmit only on definitive failure.
- **MVP scope** is the `PRD.md` §11 acceptance flow; everything tagged P1 is post-MVP.

## Repository structure

```text
paysplit/
├── frontend/                  # React + Vite web client
│   ├── public/
│   ├── src/                   # assets, components, pages, layouts, hooks,
│   │                          # services, context, utils, routes (+ styles)
│   └── package.json
├── backend/                   # Python + FastAPI service
│   ├── app/                   # api, models, schemas, services, integrations,
│   │                          # scheduler, webhooks, security, utils,
│   │                          # config.py, database.py, main.py
│   ├── migrations/            # Alembic migrations
│   ├── tests/
│   └── requirements.txt
├── database/
│   ├── schema.sql             # PostgreSQL bootstrap schema (docs/Database-Design.md)
│   └── seed.sql               # Non-sensitive sandbox seed data
├── docs/                      # The specification pack listed above
├── .env.example               # Copy to .env; never commit real secrets
├── .gitignore
├── README.md
└── docker-compose.yml         # Local PostgreSQL (frontend/backend run natively)
```

## Local quick start

```bash
cp .env.example .env           # adjust credentials; provider keys stay blank/sandbox-only
docker compose up -d           # PostgreSQL; schema.sql + seed.sql initialise on first start
```

Environment files: the root `.env` is read by Docker Compose and by the backend (the backend settings loader checks both the working directory and the repo root, so `uvicorn` works from the repo root or from `backend/`). The frontend defaults to same-origin `/api` requests; Vite proxies them to FastAPI at `http://127.0.0.1:8000`. Copy `frontend/.env.example` to `frontend/.env.local` to set `API_PROXY_TARGET` if the backend runs elsewhere. Set `VITE_API_BASE_URL` only when a deployed frontend must call a separate public API origin.

Database note: a Compose-initialized database already matches the Alembic baseline — run `alembic stamp head` against it before any `alembic upgrade` (see `docs/Database-Design.md` §6 baseline procedure).

Backend and frontend have no Dockerfiles yet, so run them natively:

```bash
# Backend (from backend/): installs deps and serves GET /health on :8000
pip install -r requirements.txt
alembic upgrade head   # fresh database (or: alembic stamp head on a schema.sql-initialized DB)
uvicorn app.main:app --reload --port 8000
pytest            # allocation-engine + health + model tests

# Frontend (from frontend/): Vite dev server on :5173
npm install
npm run dev
```

## Submission checklist (Assessment Scope §12)

- [ ] Code repository with this README: setup, architecture overview, how to run
- [ ] Working deployment (live URL) on a free host — frontend + backend kept awake per the scheduler verdict above
- [ ] 3–5 minute demo video walking through the solution
- [ ] Tool-choice writeup — `docs/Tool-Choices.md` (tools/sandboxes/platforms and why; finalize with the *actual* accounts/versions used)
- [ ] Canonical-contract reconciliation completed once the Talent Nation OpenAPI spec is in hand (`docs/API-Documentation.md`)

## Product example

Monthly income: ₦600,000  
- Tithe: 10% = ₦60,000
- Mother: ₦100,000
- Brother: ₦50,000
- Savings: ₦200,000
- Remaining: ₦190,000

All monetary values are represented internally as integer minor units (kobo for NGN), never floating-point values.
