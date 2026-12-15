# PaySplit — Product Requirements Document (PRD)

**Version:** 1.1  
**Status:** Project specification (allocation, auth, mobile and scope decisions frozen 9 December 2026)

## 1. Product overview

PaySplit is a personal-finance application that routes a user's incoming salary into destinations such as savings, obligations, and transfers to other people according to rules configured by the user. A split can run on a monthly pay cycle or through a user-triggered “Run now” action.

Per the Talent Nation Assessment Scope (§2, §7) the *product* has both a web and a mobile app sharing one API, built by different roles/tracks. **This repository targets the Full-Stack track (§7/§10, 5–7 days): the responsive web client plus the backend API, end to end.** The native mobile app is the separate Mobile Engineer deliverable consuming the same API and is out of scope for this repo (not P1 of this build — see §5). If the per-role instruction sheet assigns a different track to this submission, §5 scope tags must be adjusted to that sheet.

## 2. Problem statement

People often receive income into one account and manually distribute it across many obligations and savings goals. Manual distribution takes time, is easy to forget, and makes it difficult to maintain a reliable record of where money went.

PaySplit aims to make this process predictable, transparent, and auditable.

## 3. Product goals

- Allow a user to register and securely access an account.
- Verify identity using a regional KYC provider sandbox.
- Let users configure wallets, beneficiaries and salary split rules.
- Calculate allocations deterministically and accurately.
- Execute a split on a schedule or on demand in sandbox mode.
- Keep an auditable ledger and transaction history.
- Notify users about verification and money-movement events.
- Provide clear status, receipts and statements.

## 4. Users and key needs

### Primary user — salaried individual
Needs to distribute each salary consistently without manually calculating every destination.

### Beneficiary
A person or business receiving a payout configured by the account holder. Beneficiaries do not need access to the account holder's dashboard in the initial scope.

### Product operator / support role
Needs traceable events, provider references, failure reasons and audit history to investigate issues. An operator console is a later-stage capability unless required by the role-specific assessment.

## 5. Scope

### In scope
Items are tagged **MVP** (required for the §11 acceptance flow) or **P1** (post-MVP; do not block the sandbox assessment).

- Email/password authentication, sessions and password reset. **MVP**
- OTP authentication. **In assessment scope** (Scope §4: "email+password or OTP"); sequenced after the email/password core in this build (reserved endpoints in `API-Documentation.md` §2), not excluded. MFA is a bonus (Scope §4).
- KYC identity verification and liveness through a real provider sandbox. **MVP**
- Income source linking or simulated salary pay-in through a payment sandbox. **MVP**
- Savings wallets and beneficiary management. **MVP**
- Fixed-amount and percentage split rules with order/priority. **MVP**
- Monthly scheduled execution and manual execution. **MVP**
- Sandbox transfers and savings movements. **MVP**
- Double-entry ledger and transaction history. **MVP**
- Dashboard, search, filters, CSV receipts/statements. **MVP** — PDF receipts/statements are also required for a complete submission (Scope §6); delivered after the CSV core, before submission (not optional polish).
- In-app and email notifications. **MVP**
- Profile and security settings. **MVP**
- Audit logging, observability, rate limiting and automated tests. **MVP**
- User data export. **Required for a complete submission** (Scope §6), delivered after the core flows.
- Native mobile client. **Separate Mobile-Engineer track** (Scope §7/§11) against the same API; out of scope for this Full-Stack repo.

### Out of scope for this sandbox build
- Real-money movement.
- Production banking or custody.
- Credit, lending or investment products.
- Unapproved use of real identity documents or live customer funds.
- Production-grade regulatory/legal claims.

## 6. Functional requirements

### Authentication
Decided in v1.1 (see `API-Documentation.md` §2 and `Security.md` §1):
- Users can create an account and sign in with email/password; passwords are stored only as Argon2 hashes.
- Access uses a short-lived JWT (15 minutes, `Authorization: Bearer`); a rotating refresh token is stored only as a hash in the `sessions` table, sent as an `httpOnly`, `Secure`, `SameSite=Lax` cookie on web, and kept in secure storage by mobile clients.
- Users can reset passwords, list sessions and terminate any session (including revoking its refresh token).
- Email verification (v1.1): registration emails a verification link; unverified users may sign in and configure rules, but password reset and email notifications require a verified email (in-app notifications always work). See `API-Documentation.md` §2.
- Sensitive endpoints require authentication and authorization; authorization always derives the user from the token, never from a client-supplied user ID.

### KYC
- A user can start identity verification.
- Nigeria path supports NIN and/or BVN verification plus selfie/liveness through a Nigerian provider sandbox such as Dojah, Smile ID or Prembly.
- Verification state is normalized internally: `not_started`, `pending`, `in_review`, `approved`, `rejected`, `requires_action` (provider-normalized subset and mapping: `System-Architecture.md` §5).
- Regional paths (Scope §3.1): this submission implements the **Nigeria** path (NIN and/or BVN + liveness via a Nigerian provider sandbox); the region router selects the adapter from the user's `country_code`, keeping the international path behind the same port for the track that builds it.
- Users may create split rules while unverified.
- Disbursement is blocked until KYC is approved, with **tiered limits** (Scope §3, rule 12): Tier 0 (unverified) external disbursement limit ₦0; Tier 1 (approved) ₦5,000,000 per pay cycle in sandbox defaults (configurable).
- Provider callbacks are verified before changing verification state.

### Income, wallets and beneficiaries
- A user can configure an income source or trigger a simulated pay-in in sandbox mode.
- A user can create and view savings wallets.
- A user can add, edit, deactivate and view beneficiaries.
- Payout details are protected and masked in normal UI views.

### Split rules
- Rules support fixed amounts and percentages.
- Rules have a destination, active state and explicit priority/order.
- Rule save validates shape, ranges and cumulative percentage ≤ 100%; total-vs-income validation happens at preview and execution (§7 rule 6).
- The engine's deterministic rounding and remainder handling are frozen in §7A.
- Over-allocation is rejected or explicitly handled according to the agreed rule policy; it must never silently create money.
- Insufficient funds are reported clearly and do not create an unbalanced ledger.

### Execution
- A user can preview a split before execution.
- A user can run a split manually.
- A monthly scheduler can initiate a split for the configured pay cycle, but only once a matching income event exists for that cycle (salary is never assumed deposited, §7 rule 11). If none exists yet, the scheduler records/skips that check and notifies `income_missing`; it retries on later daily checks.
- A given user/pay-cycle execution must not be duplicated.
- Provider calls are safe to retry using idempotency controls: one deterministic provider idempotency key per allocation, reused across attempts (§7 rule 9).
- Partial success and failed transfers are represented explicitly.
- KYC approval is required before any execution containing a beneficiary disbursement (§7 rule 8); wallet-only executions may run unverified.

### Ledger and transaction history
- Every money movement has balanced debit and credit entries.
- Ledger entries are immutable; corrections use reversing/compensating entries.
- Balances are derived from **posted** ledger journals only; draft (intent) journals for in-flight provider transfers do not move balances and are shown separately as pending outgoing amounts on the dashboard.
- Transactions expose pending, success, failed and retrying states.
- Users can filter and paginate history.
- Users can download receipts and account statements in CSV (core MVP) and PDF (required for a complete submission, Scope §6).

### Dashboard and notifications
- Dashboard shows balances (posted), pending outgoing (draft journals), next scheduled split, recent activity and KYC state.
- In-app and email notifications cover (Scope §6 matrix): verification approved/rejected (email result + in-app), split executed full or partial (in-app + email summary), transfer failed or retrying (in-app + email alert), insufficient funds (in-app + email), upcoming scheduled split (in-app + email), new-login/security alerts (in-app + email), and reconciliation mismatches (in-app). Transactional emails additionally include welcome/verify and a receipt emailed per disbursement, plus a monthly split summary (Scope §6).
- UI supports loading, empty, error and success states.

### Settings and privacy
- Users can update profile and security settings.
- Users can export their data (required for a complete submission, Scope §6; delivered after core flows).
- Sensitive personal data is not written to logs.

## 7. Core business rules

1. **Currency:** each monetary amount includes a currency code.
2. **Representation:** store NGN in integer kobo; do not use floating-point arithmetic for money.
3. **Priority (frozen v1.1):** lower numeric priority executes first; ties break by rule `created_at`, then rule `id` — fully deterministic. See the algorithm in §7A.
4. **Percentage calculation (frozen v1.1):** percentages apply to the gross income amount using integer basis points, rounded **down** (floor) to whole minor units; no floating-point anywhere. See §7A.
5. **Remainder:** unallocated remainder stays in the user's available balance in the MVP. An explicit remainder destination is P1 (not modelled in v1.1).
6. **Over-allocation:** if planned allocations exceed the income amount, preview and execution are rejected with `OVER_ALLOCATION` and nothing is posted. At rule save time only shape/range/cumulative-percentage (>100%) checks apply, because income varies per cycle.
7. **Insufficient funds:** execution is rejected before any provider call when planned allocations exceed the available income-event amount; there is no implicit partial allocation. Partial success arises only from provider failures after a valid plan is committed (§7A step 6).
8. **KYC gate (granularity frozen v1.1):** rules may be configured before verification. An execution is rejected with `KYC_REQUIRED` before anything is committed if its plan contains any beneficiary disbursement and KYC is not approved. Wallet-only (internal) executions may run unverified. There is no KYC-driven partial execution.
9. **Idempotency:** one execution per user and pay-cycle key; retries must not create duplicate payouts. Each allocation has one deterministic provider idempotency key (`paysplit:{execution_id}:{allocation_id}`) reused across all its attempts; before any retry resubmission the service must query the provider's transaction status for the previous attempt and only resubmit on a definitive failure/not-found.
10. **Ledger:** each posted journal balances; no direct editing/deletion of posted ledger entries. Split journals start as `draft` (intent) and are `posted` only when their allocation settles (wallet allocations settle immediately); failed provider allocations have their draft journal `void`ed — never posted, never silently reallocated.
11. **Income before execution:** an execution always splits a specific recorded `income_events` row carrying its `pay_cycle_key` (assigned when the event is recorded, defaulting from the user's `pay_day` anchor). The scheduler executes a cycle only when a matching income event exists; otherwise it skips and notifies.
12. **Tiered disbursement limits:** per pay cycle, total beneficiary disbursements must not exceed the user's tier limit — Tier 0 unverified ₦0 (no external disbursement; wallet-only executions unaffected), Tier 1 KYC-approved ₦5,000,000 sandbox default (500,000,000 kobo, configurable via environment). Breach rejects before commit with `TIER_LIMIT_EXCEEDED` (422). Limits are config, not code constants, so per-role/provider rules can retune them without schema change.
13. **Missed runs:** the scheduler scans daily and on startup backfills a missed *current* cycle if its income event exists; it never auto-executes a stale past cycle (the earlier cycle is surfaced by notification/audit as missed, and the user may run it manually against that cycle's income event while it is still the latest unexecuted cycle).

### 7A. Frozen allocation algorithm (v1.1)

Inputs: one income amount (`income_amount_minor`, `currency`) and the user's active rules.

1. **Order** rules by `priority` ASC, `created_at` ASC, `id` ASC.
2. **Plan** each rule: fixed → `fixed_amount_minor`; percentage → `floor(income_amount_minor × percentage_basis_points / 10_000)` (of **gross** income, independent of earlier rules).
3. **Validate:** if the sum of planned amounts exceeds the income amount, reject with `OVER_ALLOCATION` (422); post nothing, call no provider. Also validate KYC/tier limits (rules 8/12): beneficiary total above the tier limit rejects with `TIER_LIMIT_EXCEEDED` (422). Manual runs also send the preview's `expected_total_allocated_minor`/`expected_remaining_minor`; if the server-recomputed plan differs, reject with `PLAN_CHANGED` (409) and execute nothing — the client must re-preview and re-confirm. The preview is therefore the exact plan that executes.
4. **Remainder** = income − planned total (≥ 0); it remains in the user's available-balance ledger account (no journal entry).
5. **Commit** the execution (initially `draft`, inside the creation transaction) and planned allocations in one database transaction, with one **draft** ledger journal per allocation and initial payment attempts. Wallet allocations settle immediately: their journals are `posted` in the same transaction. Beneficiary journals stay `draft` until provider confirmation — balances derive from posted journals only, with drafts surfaced as pending outgoing.
6. **Execute** provider transfers per beneficiary allocation. On confirmation, post that allocation's journal and mark it `success`; on definitive failure, `void` its draft journal and mark it `failed`. Execution aggregates: `success` when every allocation succeeded, `partial` when at least one succeeded and the rest failed, `failed` when none succeeded, `pending` while any are outstanding. Planned amounts are never silently reallocated to other destinations.
7. **Idempotency:** the unique `(user_id, pay_cycle_key)` constraint and the client `Idempotency-Key` make scheduler and manual runs converge on one execution per cycle.

Worked rounding example: income `100_01` minor units (₦100.01) with a 33.33% rule (3333 basis points) plans `floor(10001 × 3333 / 10000) = 3333` minor units; the unallocated fraction stays in the remainder, so totals always reconcile exactly.

## 8. Illustrative allocation

Income: ₦600,000 (60,000,000 kobo)

| Destination | Rule | Amount |
|---|---:|---:|
| Tithe | 10% | ₦60,000 |
| Mother | Fixed | ₦100,000 |
| Brother | Fixed | ₦50,000 |
| Savings | Fixed | ₦200,000 |
| **Total allocated** | | **₦410,000** |
| **Remaining** | | **₦190,000** |

This is an illustrative example, not a universal default.

## 9. Non-functional requirements

- **Security:** authentication/authorization, least privilege, protected PII, secret management and audited sensitive actions.
- **Reliability:** idempotent execution, safe retries, webhook reconciliation and duplicate-run prevention.
- **Correctness:** deterministic allocation calculations and balanced ledger journals.
- **Accessibility:** WCAG 2.2 AA is required for web *and* mobile in the full product (Scope §6). This Full-Stack repo delivers WCAG 2.2 AA for the web client (including mobile viewports of the responsive site); the native-mobile track owns its own WCAG 2.2 AA assessment. "Mobile viewport" in §10 means responsive web in this repo.
- **Localization:** correct currency formatting and timezone-aware scheduling.
- **Performance:** paginate potentially large transaction lists; avoid loading unbounded history.
- **Observability:** structured logs, health checks and error tracking.
- **Maintainability:** provider adapters isolate vendor-specific SDKs from core financial logic.
- **Testability:** unit, integration and end-to-end tests cover money logic, failure paths and permissions.

## 10. Success measures

Proposed project-quality targets (not official Talent Nation scoring thresholds):
- All allocation-engine unit tests pass, including rounding and insufficient-funds cases.
- Every posted ledger journal balances.
- Repeated execution requests with the same idempotency key produce no duplicate transfer.
- Webhook retries do not duplicate state transitions or payouts.
- Core user flows work in supported browser/mobile viewports.
- Setup and test instructions can be followed from a clean checkout.

## 11. Acceptance criteria

The initial product is acceptable when a user can register, complete sandbox KYC, configure beneficiaries and rules, preview a split, trigger a sandbox execution, inspect the resulting ledger/transactions, and receive status notifications. The system must prevent disbursement before KYC approval, prevent duplicate execution, preserve balanced ledger entries, and clearly represent provider failures and partial outcomes.
