# PaySplit — Proposed API Documentation

**Base path:** `/api/v1`  
**Format:** JSON over HTTPS  
**Version:** 1.1 (9 December 2026 — auth, pagination, idempotency and error-status decisions frozen)
**Contract note:** Talent Nation provides a canonical OpenAPI specification and a hosted reference sandbox of the PaySplit API (Assessment Scope §8) — "the OpenAPI contract is the backbone of the project… the single source of truth for the API" (§8). This document is the candidate-built backend's proposed contract. Backend/Full-Stack candidates build their own API (Scope §8), but it must be reconciled with the canonical contract before client integration is frozen; whether Talent Nation hosts the reference sandbox or provides the spec only is an open question in Scope §14, so reconciliation targets the spec in either case.

**Precedence and change procedure (v1.1):** the canonical contract supersedes this document wherever they conflict. Procedure: (1) obtain the canonical OpenAPI spec, (2) delta-assess every v1.x endpoint against it, (3) publish a v1.2 (or `/api/v2`) revision aligning routes/schemas/status codes, (4) confine client changes to the frontend `services/` layer. Until reconciliation completes, this v1.1 document is the working contract for backend-led development. Do not hard-code contract assumptions outside the services layer.

## 1. Conventions

- Use JSON request/response bodies.
- Use ISO 8601 timestamps with timezone offsets.
- Use integer minor units for money and include `currency` (e.g. `amount_minor: 60000000`, `currency: "NGN"`).
- Paginate list endpoints with `limit` (default 20, max 100) and `offset` query parameters; list responses are `{ "items": [...], "total": N, "limit": ..., "offset": ... }`.
- Require authentication (`Authorization: Bearer <access_token>`) except for registration, login, password reset, provider callbacks and `GET /health`.
- Require an `Idempotency-Key` header on `POST /executions` and `POST /executions/{id}/retry`. Keys are scoped per user; replaying a key with the same request returns the original result, and the unique `(user_id, pay_cycle_key)` constraint additionally prevents duplicate executions per cycle.
- IDs are UUIDs. Each income event carries a server-assigned `pay_cycle_key` (`YYYY-MM`, from the user's `pay_day` anchor in their timezone, set when the event is recorded; `POST /income-events/simulate` may override it for sandbox testing). Executions copy the key from their income event — it is never derived from `received_at`, and clients do not supply it.
- Resource status vocabularies and transitions: executions `draft → pending → partial | success | failed` (`draft` exists only inside the creation transaction and is not a client-visible resting state); allocations `pending → success | failed`; payment attempts `pending → success | failed`; transactions are a user-facing projection of executions/payment attempts (`pending | success | failed | retrying`) and never diverge from them. See `System-Architecture.md` §8.
- Never return secrets or unmasked sensitive payout/identity data.

## 2. Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Create user account |
| POST | `/auth/login` | Authenticate |
| POST | `/auth/logout` | End current session |
| POST | `/auth/refresh` | Refresh access credentials |
| POST | `/auth/password/forgot` | Start password reset |
| POST | `/auth/password/reset` | Complete password reset (requires a verified email) |
| POST | `/auth/email/verify` | Confirm email with the emailed token |
| POST | `/auth/email/resend-verification` | Re-send the verification email |
| POST | `/auth/otp/request` | Request a one-time passcode (**in assessment scope**, Scope §4; implemented after email/password core) |
| POST | `/auth/otp/verify` | Exchange a one-time passcode for tokens (same sequencing as above) |
| GET | `/auth/sessions` | List the current user's refresh sessions |
| DELETE | `/auth/sessions/{session_id}` | Revoke one session |
| GET | `/users/me` | Get current profile |
| PATCH | `/users/me` | Update permitted profile fields (incl. `timezone`, `pay_day`) |

Authentication decision (v1.1): email/password with Argon2 hashing; access is a 15-minute JWT sent as a Bearer token; `/auth/refresh` exchanges a rotating refresh token (stored server-side only as a hash in `sessions`) and revokes the presented token. On web the refresh token travels in an `httpOnly`, `Secure`, `SameSite=Lax` cookie. OTP login is in assessment scope (Scope §4) and sequenced after the email/password core — its endpoints are reserved above. Registration sends a verification email and sets `email_verified_at` on confirmation; unverified users may sign in/configure rules, but password reset and email notifications require verification (in-app notifications always fire).

## 3. KYC

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/kyc/sessions` | Start provider verification |
| GET | `/kyc/status` | Get normalized verification status |
| POST | `/webhooks/kyc/{provider}` | Receive verified provider callback |

Normalized KYC statuses: `not_started`, `pending`, `in_review`, `approved`, `rejected`, `requires_action`. The provider-normalized subset is `pending | in_review | approved | rejected` (Scope Appendix B); `not_started` (no session yet) and `requires_action` (e.g. liveness pending) are internal states mapped at the adapter boundary (`System-Architecture.md` §5). Verification is regional: the server selects the adapter from the user's `country_code` (Scope §3.1); this submission builds the Nigeria adapter. Tiered disbursement limits by KYC tier are enforced at execution (`PRD.md` rule 12), not here.

## 4. Wallets and beneficiaries

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/wallets` | List user wallets |
| POST | `/wallets` | Create savings wallet |
| GET | `/wallets/{wallet_id}` | Wallet details |
| GET | `/beneficiaries` | List beneficiaries |
| POST | `/beneficiaries` | Add beneficiary |
| GET | `/beneficiaries/{beneficiary_id}` | Beneficiary details |
| PATCH | `/beneficiaries/{beneficiary_id}` | Update beneficiary; `status: "active"` reactivates a deactivated beneficiary |
| DELETE | `/beneficiaries/{beneficiary_id}` | Deactivate beneficiary (soft; reversible via PATCH) |

## 5. Income and split rules

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/income-sources` | List configured income sources |
| POST | `/income-sources` | Create/link supported source |
| POST | `/income-events/simulate` | Create clearly labeled sandbox income event |
| GET | `/split-rules` | List split rules |
| POST | `/split-rules` | Create rule |
| GET | `/split-rules/{rule_id}` | Get rule |
| PATCH | `/split-rules/{rule_id}` | Update rule; `is_active: true` reactivates a deactivated rule |
| DELETE | `/split-rules/{rule_id}` | Deactivate rule (soft; reversible via PATCH) |
| POST | `/split-rules/preview` | Preview allocation for an income amount |

## 6. Executions and transactions

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/executions` | Create/run a manual split |
| GET | `/executions` | List executions |
| GET | `/executions/{execution_id}` | Execution detail |
| POST | `/executions/{execution_id}/retry` | Retry a failed allocation: first queries provider status for the last attempt, and resubmits only on definitive failure — reusing the allocation's deterministic provider idempotency key (`paysplit:{execution_id}:{allocation_id}`) |
| GET | `/transactions?status=&date_from=&date_to=&search=` | Filtered, paginated transaction history |
| GET | `/transactions/{transaction_id}` | Transaction detail |
| GET | `/transactions/{transaction_id}/receipt` | Download a receipt — CSV in core MVP, PDF required for a complete submission (Scope §6) |
| GET | `/statements` | Download a CSV statement for a `from`/`to` date range |

## 7. Dashboard and notifications

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/dashboard/summary` | Posted balances, pending outgoing (draft journals), next split and recent activity |
| GET | `/users/me/export` | Download the user's data as JSON (required for a complete submission, Scope §6; after core flows) |
| GET | `/notifications` | List notifications |
| PATCH | `/notifications/{notification_id}` | Mark notification read |
| GET | `/health` | Service health check — unversioned, at the service root (not under `/api/v1`), unauthenticated, for load-balancer/platform probes |

## 8. Payment webhook

`POST /webhooks/payments/{provider}`

The endpoint must:
1. Verify provider signature/authenticity.
2. Persist the event with a unique provider event identifier.
3. Be safe when the same event is delivered more than once.
4. Update the associated payment/transfer state.
5. Trigger reconciliation when required.
6. Avoid trusting client-supplied status changes.

`POST /split-rules/preview` applies the frozen allocation algorithm (`PRD.md` §7A) to the caller's active rules and returns `OVER_ALLOCATION` (422) when planned allocations exceed the given income. It creates no records.

## 9. Example payloads

### Preview request
```json
{
  "income_amount_minor": 60000000,
  "currency": "NGN"
}
```

### Preview response
```json
{
  "currency": "NGN",
  "income_amount_minor": 60000000,
  "allocations": [
    {"rule_id": "3f5b1c2e-0000-4000-8000-000000000001", "label": "Tithe", "amount_minor": 6000000},
    {"rule_id": "3f5b1c2e-0000-4000-8000-000000000002", "label": "Mother", "amount_minor": 10000000},
    {"rule_id": "3f5b1c2e-0000-4000-8000-000000000003", "label": "Brother", "amount_minor": 5000000},
    {"rule_id": "3f5b1c2e-0000-4000-8000-000000000004", "label": "Savings", "amount_minor": 20000000}
  ],
  "total_allocated_minor": 41000000,
  "remaining_minor": 19000000
}
```

### Execution request
`pay_cycle_key` is copied server-side from the income event (see §1). Manual runs include the preview's expected totals as a change guard: if the server-recomputed plan differs (rules or income changed since preview), the request fails with `PLAN_CHANGED` (409) and nothing executes. Scheduler-originated runs omit the guard (the server plan is authoritative and recorded).
```json
{
  "income_event_id": "3f5b1c2e-0000-4000-8000-000000000010",
  "expected_total_allocated_minor": 41000000,
  "expected_remaining_minor": 19000000
}
```

## 10. Error response shape

```json
{
  "error": {
    "code": "KYC_REQUIRED",
    "message": "Complete identity verification before disbursement.",
    "request_id": "req_123"
  }
}
```

Error codes and their HTTP statuses (frozen v1.1):

| Code | HTTP status | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 400 | Malformed/invalid request payload |
| `UNAUTHORIZED` | 401 | Missing/expired access token |
| `FORBIDDEN` | 403 | Authenticated but not permitted |
| `KYC_REQUIRED` | 403 | Execution plan contains a beneficiary disbursement but KYC is not approved (wallet-only executions may run unverified) |
| `NOT_FOUND` | 404 | Resource does not exist (or is not owned by the caller) |
| `DUPLICATE_EXECUTION` | 409 | An execution already exists for this user + pay cycle |
| `PLAN_CHANGED` | 409 | Server-recomputed plan differs from the previewed expected totals; re-preview and re-confirm |
| `OVER_ALLOCATION` | 422 | Planned allocations exceed the income amount (preview or execution) |
| `INSUFFICIENT_FUNDS` | 422 | Available funds below planned allocations |
| `TIER_LIMIT_EXCEEDED` | 422 | Planned beneficiary disbursements exceed the user's KYC-tier per-cycle limit (`PRD.md` rule 12) |
| `RATE_LIMITED` | 429 | Too many requests to a sensitive endpoint |
| `PROVIDER_ERROR` | 502 | Sandbox provider failure; safe to retry with the same idempotency key |
