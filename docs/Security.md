# PaySplit — Security and Privacy Specification

## 1. Identity and access
- Hash passwords with Argon2; never store plaintext passwords.
- Access credentials (frozen v1.1): short-lived JWTs (15 min) sent as Bearer tokens — never stored in web `localStorage`. Refresh tokens rotate on every use, are stored server-side only as hashes in `sessions`, travel in `httpOnly`/`Secure`/`SameSite=Lax` cookies on web (secure storage on mobile), and are revoked on use, logout, session termination and password reset.
- Enforce authorization on every user-owned resource; never trust a user ID supplied by the client.
- Verify email ownership at registration (`email_verified_at`); password reset and email notifications require a verified email.
- Rate-limit login, password reset, KYC start and other sensitive endpoints (SlowAPI).
- MFA is a bonus (Scope §4): if built, sequence it with/after OTP login, storing factors per the same secret-handling rules.

## 2. Secrets and configuration
- Keep API keys, database credentials, JWT signing keys and webhook secrets in environment/host secret storage.
- Commit only `.env.example` with placeholder names.
- Never place secrets in frontend bundles, logs, screenshots or repository history.
- Rotate exposed credentials immediately.

## 3. PII and KYC
- Minimize collected identity data.
- Prefer provider references and normalized status over retaining raw identity documents.
- Encrypt sensitive payout details at rest where appropriate and mask them in UI responses.
- Never log full NIN/BVN, account numbers, access tokens or identity payloads. For `webhook_events`, store only the SHA-256 digest of the raw payload plus an allowlisted redacted copy (event type, provider reference, normalized status), purged after 90 days (`Database-Design.md` §3).
- Retention/deletion (v1.1): users with posted ledger activity are never hard-deleted — closure sets `status='closed'`, revokes sessions and anonymizes PII while retaining financial history (`Database-Design.md` §3A). Revisit before any real-user handling.

## 4. Financial integrity
- Use integer minor units and explicit currency.
- Use database transactions around financial state transitions.
- Use idempotency keys and unique constraints to prevent duplicate operations.
- Keep ledger journals balanced and posted entries immutable.
- Verify provider webhooks and deduplicate provider event IDs.
- Reconcile internal records with provider status.
- No real-money movement in the assessment project.

## 5. API and application security
- Validate all request payloads with strict schemas.
- Apply least privilege to database and provider credentials.
- Use HTTPS in deployed environments.
- Configure CORS narrowly.
- Protect against injection through parameterized ORM/database operations.
- Avoid leaking internal exceptions or sensitive provider responses to clients.
- Audit sensitive actions: logins, KYC transitions, rule changes, executions and payout changes.

## 6. Operational controls
- The internal scheduler tick (`POST /api/v1/internal/scheduler/tick`, used by the free external cron to wake/trigger the scheduler) requires a dedicated secret header (`X-Scheduler-Secret`, environment-held, rotatable), is not a public/user route, accepts no user data, and is rate-limited/audited like other sensitive endpoints.
- Structured logs with correlation/request IDs.
- Health checks and error monitoring.
- Backups and migration discipline for persistent data.
- Document incident response for leaked keys, suspicious logins and provider compromise.
- Test failure paths, duplicate webhooks, concurrency and retry behaviour.
