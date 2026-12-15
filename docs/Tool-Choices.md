# PaySplit — Tool Choices and Rationale

This is the selected project stack. The Talent Nation brief allows candidates to choose and justify free tools/sandboxes; these choices are not claimed to be mandatory provider choices.

| Area | Selected tool | Reason |
|---|---|---|
| Frontend | React + Vite | Component-based UI and fast development workflow |
| Styling | Tailwind CSS | Consistent responsive styling |
| Backend | Python + FastAPI | Typed request/response models and automatic OpenAPI documentation |
| Database | PostgreSQL | Relational integrity and transactional guarantees |
| ORM | SQLAlchemy | Structured database access |
| Migrations | Alembic | Versioned schema changes |
| Authentication | JWT access (15 min) + rotating refresh tokens hashed in `sessions` | Frozen v1.1: Bearer access token; refresh token in `httpOnly`/`Secure`/`SameSite=Lax` cookie on web, secure storage on mobile; presented refresh tokens are revoked on use |
| Password hashing | Argon2 (`argon2-cffi`) | Purpose-built password hashing |
| Scheduler | APScheduler (in-process) + free external cron wake/tick | MVP monthly cycles on a single backend instance. Free-only constraint (Scope §9): a free cron service (cron-job.org / scheduled GitHub Action) pings `/health` to prevent spin-down and calls the secret-guarded `/internal/scheduler/tick`. Worker queue/outbox is P1 |
| Rate limiting | SlowAPI | Throttles login, password reset and KYC start |
| Mobile client | Separate track (not this repo) | Scope §7 assigns the native mobile app to the Mobile Engineer role against the same API. This Full-Stack repo builds responsive web; it must not claim the mobile deliverable |
| Statements | CSV (core MVP); PDF required for complete submission | Scope §6 requires downloadable CSV/PDF; sequence PDF after CSV core rather than excluding it |
| KYC sandbox | Dojah (planned) | Nigeria identity/liveness provider choice; current adapter is a scaffold and does not call Dojah |
| Payments sandbox | HePaid | Current NGN test-mode adapter for virtual accounts and payouts; confirm sandbox credentials, supported flows and webhook setup against the provider account |
| Email | Brevo | Transactional email on the free tier using a verified *sender address* — no custom domain required (Resend without a domain only delivers to the account owner's address). Set `BREVO_API_KEY` + `EMAIL_FROM` to a Brevo-verified sender |
| Testing | Pytest | Unit and integration testing |
| Frontend hosting | Vercel | Static frontend deployment option |
| Backend hosting | Render free tier + free external cron wake/tick | Python API hosting within the free-only constraint (Scope §9 — no paid subscription required). The cron ping keeps the free instance awake for scheduler demonstration; see Scheduler row |
| Database hosting | Neon or Supabase | Managed PostgreSQL options |
| Error monitoring | Sentry | Error visibility and diagnosis |

## Provider validation checklist

For each provider (**Phase-0 gate**, `System-Architecture.md` §5 — record pass/fail per item; a failed item follows the documented fallback, never a disguised fake):
- Confirm account eligibility and country support.
- Confirm sandbox/test-mode availability.
- Confirm the exact KYC steps and webhook verification mechanism.
- Confirm the exact pay-in and transfer capabilities needed.
- Confirm test credentials and callback URL requirements.
- Never put provider secrets in frontend code or Git.
- Ensure tests use sandbox credentials only. Test doubles implementing the provider ports are permitted in automated tests only — never presented as a working provider integration in a demo (v1.1).

## Trade-offs

- FastAPI provides an OpenAPI schema quickly, but the generated contract must still be reviewed and aligned with any official Talent Nation contract.
- JWTs are convenient for API clients, but token storage, expiry, refresh, revocation and CSRF/XSS risks must be handled deliberately. (v1.1 decision: short-lived Bearer access tokens never in web storage; rotating, server-hashed refresh tokens in `httpOnly` cookies, revoked on use/logout/session-termination.)
- A managed PostgreSQL service reduces operational setup but free-tier limits and sleep/availability policies may affect demos.
- Free-tier backend hosting that sleeps (e.g. Render free) threatens the monthly scheduler. Mitigation within the free-only constraint: an external free cron pings `/health` inside the spin-down window and ticks the scheduler daily; the unique user+pay-cycle constraint prevents double execution when the instance wakes or a tick repeats. If the cron fails, cycles are skipped-and-notified (missed-run handling, `PRD.md` rule 13), never duplicated.
- APScheduler in-process is deliberately simple for the MVP; it assumes one backend instance. Horizontal scaling requires the P1 outbox/worker design.
- Provider adapters add initial structure but prevent vendor SDKs from contaminating the financial core.
