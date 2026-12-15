# PaySplit — Database Design

**Version:** 1.1 (9 December 2026 — missing columns, status vocabularies, account chart and deletion policy frozen)

## 1. Database principles

- PostgreSQL relational database.
- UUID primary keys (or another consistently generated opaque identifier).
- UTC timestamps stored with timezone.
- Monetary values stored as integer minor units with an explicit currency code.
- Foreign keys enforce relationships.
- Unique constraints enforce idempotency and provider-event uniqueness.
- Posted ledger records are immutable.
- Sensitive identity and payout data must be minimized and protected.

## 2. Core entities

| Table | Purpose |
|---|---|
| `users` | Account identity and login metadata |
| `sessions` | Active/revocable authentication sessions |
| `kyc_verifications` | Normalized KYC state and provider reference |
| `income_sources` | Linked or configured income source metadata |
| `income_events` | Recorded or sandbox-simulated income events |
| `wallets` | User savings wallets |
| `beneficiaries` | Payout recipients and protected destination details |
| `split_rules` | Fixed/percentage rules and priority |
| `split_executions` | One split run for an income event/pay cycle |
| `execution_allocations` | Per-rule planned/actual allocation outcome |
| `payment_attempts` | Individual provider pay-in/transfer attempts |
| `transactions` | User-facing financial activity records |
| `accounts` | Ledger account chart |
| `ledger_journals` | Accounting event grouping |
| `ledger_entries` | Immutable debit/credit journal lines |
| `webhook_events` | Provider callback inbox and deduplication |
| `notifications` | In-app notification records |
| `audit_logs` | Sensitive action history |
| `idempotency_records` | Request idempotency tracking |

## 3. Important columns (conceptual schema)

### users
- `id` PK
- `full_name`
- `email` UNIQUE (case-insensitive)
- `password_hash` (Argon2)
- `email_verified_at` nullable (set by the email-verification flow; gates password reset and email notifications)
- `status` (`active`, `suspended`, `closed`)
- `country_code` CHAR(2) NOT NULL DEFAULT `'NG'` — selects the KYC region adapter (Scope §3.1/Appendix B); this submission's region is Nigeria
- `timezone` NOT NULL DEFAULT `'Africa/Lagos'` — used for pay-cycle derivation and scheduling (v1.1)
- `pay_day` INTEGER NOT NULL DEFAULT 1 CHECK (`pay_day` BETWEEN 1 AND 28) — monthly cycle anchor day (v1.1; capped at 28 to exist in every month)
- `created_at`, `updated_at`

### sessions
- `id` PK
- `user_id` FK
- `refresh_token_hash` UNIQUE (only the hash of the rotating refresh token is stored; the presented token is revoked on use)
- `expires_at`, `revoked_at` nullable
- `created_at`

### kyc_verifications
- `id` PK
- `user_id` FK
- `provider`
- `provider_reference` UNIQUE where available
- `status` — one of `not_started`, `pending`, `in_review`, `approved`, `rejected`, `requires_action` (canonical vocabulary, `PRD.md` §6 / `API-Documentation.md` §3)
- `country_code`
- `submitted_at`, `verified_at`, `created_at`, `updated_at`

Do not store raw identity document images or full identity numbers unless required and approved. Prefer provider references and minimal masked metadata. `not_started` is a *synthesized* API state returned when no verification row exists yet (nothing is written); the first `POST /kyc/sessions` creates the row in `pending`.

### income_sources
- `id` PK
- `user_id` FK
- `provider`
- `display_name`
- `external_reference` nullable
- `status`
- `created_at`, `updated_at`

### income_events
- `id` PK
- `user_id` FK
- `pay_cycle_key` TEXT NOT NULL (`YYYY-MM`, assigned at recording from the user's `pay_day` anchor; executions copy it — never derived from `received_at`)
- `income_source_id` FK nullable for simulated events
- `amount_minor` BIGINT
- `currency` CHAR(3)
- `status`
- `received_at`
- `is_simulated` BOOLEAN
- `external_reference` nullable

### wallets
- `id` PK
- `user_id` FK
- `name`
- `currency`
- `status`
- `created_at`

### beneficiaries
- `id` PK
- `user_id` FK
- `display_name`
- `beneficiary_type`
- `provider`
- `protected_destination_reference` or encrypted payout details — encrypted at application level (AES-GCM/Fernet with a key from environment secrets, never hard-coded) before storage; API responses expose only masked values (e.g. last 4 chars)
- `status` (`active`, `inactive`) — deactivation is soft and reversible via PATCH
- timestamps

### split_rules
- `id` PK
- `user_id` FK
- `name` NOT NULL — user-facing label shown in the rule builder, previews and dashboard (e.g. "Tithe"); required by `UX-UI-Specification.md` §4D and the API preview `label` (added v1.1; previously missing)
- `destination_type` (`wallet` | `beneficiary`)
- `destination_id`
- `allocation_type` (`fixed` or `percentage`)
- `fixed_amount_minor` nullable
- `percentage_basis_points` nullable
- `priority` INTEGER
- `is_active` BOOLEAN
- timestamps

Use a CHECK constraint so fixed rules have a fixed amount and percentage rules have basis points within the permitted range. Define priority ordering explicitly.

### split_executions
- `id` PK
- `user_id` FK
- `income_event_id` FK
- `pay_cycle_key`
- `idempotency_key`
- `status` (`draft`, `pending`, `partial`, `success`, `failed`)
- `total_income_minor`
- `total_allocated_minor`
- `remaining_minor`
- `currency`
- timestamps

Add a uniqueness constraint that prevents duplicate execution for the same user and pay-cycle/income event according to the agreed execution policy.

### execution_allocations
- `id` PK
- `execution_id` FK
- `split_rule_id` FK nullable for preserved remainder
- `destination_type`
- `destination_id`
- `planned_amount_minor`
- `actual_amount_minor`
- `status` (`pending`, `success`, `failed`)
- `failure_code` nullable

### payment_attempts
- `id` PK
- `execution_allocation_id` FK nullable
- `provider`
- `provider_reference`
- `idempotency_key`
- `amount_minor`
- `currency`
- `status` (`pending`, `success`, `failed`)
- `attempt_number`
- `failure_code` nullable
- `provider_status` nullable — last status observed from the provider (reconciliation snapshot)
- `reconciled_at` nullable — last reconciliation check; mismatches surface via notification + audit + transaction detail, never silent overwrite (`System-Architecture.md` §8)
- timestamps

### transactions
- `id` PK
- `user_id` FK
- `execution_id` FK nullable
- `payment_attempt_id` FK nullable
- `type`
- `amount_minor`
- `currency`
- `status` (`pending`, `success`, `failed`, `retrying`) — a user-facing projection of executions/payment attempts, updated transactionally with them; never edited independently
- `description`
- timestamps

### accounts
- `id` PK
- `owner_user_id` FK nullable
- `account_code`
- `account_type`
- `currency`
- `status`

### ledger_journals
- `id` PK
- `execution_id` FK nullable
- `transaction_id` FK nullable
- `journal_type`
- `status` (`draft`, `posted`, `reversed`, `void`) — split-allocation journals start `draft`, become `posted` when the allocation settles, `void` on definitive provider failure (never posted, so no balance impact), and `reversed` only via a compensating journal after posting
- `idempotency_key` UNIQUE where applicable
- `posted_at`
- `created_at`

### ledger_entries
- `id` PK
- `journal_id` FK
- `account_id` FK
- `entry_side` (`debit` or `credit`)
- `amount_minor` BIGINT CHECK > 0
- `currency` CHAR(3)
- `created_at`

A posted journal must balance: sum(debits) = sum(credits) per currency. Enforce this in the ledger posting service and database-safe transaction boundary. Do not update or delete posted entries.

### webhook_events
- `id` PK
- `provider`
- `provider_event_id`
- `event_type`
- `payload_reference` — SHA-256 hex digest of the raw provider payload (integrity/dedup evidence; the raw payload itself is never stored)
- `redacted_payload` JSONB nullable — allowlisted, redacted fields only (event type, provider reference, normalized status); never identity numbers, account numbers or secrets. Purged 90 days after receipt (retention job), after which only the digest remains
- `signature_verified` BOOLEAN
- `processing_status`
- `received_at`, `processed_at`
- UNIQUE (`provider`, `provider_event_id`)

### notifications
- `id` PK
- `user_id` FK
- `type`
- `title`, `body` nullable
- `read_at` nullable
- `created_at`

### audit_logs
- `id` PK
- `user_id` FK nullable (null for system events)
- `action` (e.g. `login`, `kyc.transition`, `rule.created`, `execution.created`, `payout.changed`)
- `entity_type`, `entity_id` nullable
- `metadata` JSONB default `'{}'` — never contains secrets or unmasked PII
- `created_at`

### idempotency_records
- `id` PK
- `user_id` FK
- `idempotency_key`
- `request_hash`
- `response_reference`
- `created_at`
- UNIQUE (`user_id`, `idempotency_key`)

## 3A. Account chart, balances and deletion (v1.1 decisions)

Ledger `accounts` are created as follows (`account_code` convention):
- System accounts (seeded, `owner_user_id` NULL): `system:clearing`, `system:provider_payable`, `system:suspense`.
- Per user, on registration: `user:available` (owner = the user) — income credits and the split remainder land here.
- Per wallet, on creation: `wallet:{wallet_id}` (owner = the user). A `wallets` row and its ledger account are created in the same transaction; wallet balances are always read from the ledger, never stored on `wallets`.

Balances are **derived**: `SUM(credit entries) − SUM(debit entries)` per account and currency over **posted** journals only (a reporting view/query; no balance column anywhere). Draft journals never move balances; they are surfaced separately as pending outgoing. Journal currency is uniform per execution; mixed-currency journals are rejected by the ledger service in the posting transaction (the only reliable enforcement point, since entries carry their own `currency`).

Journal mapping (one journal per allocation; amounts in minor units):
| Event | Journal | Debit | Credit | Posted when |
|---|---|---|---|---|
| Income recorded | `income_recognition` | `system:clearing` | `user:available` | Immediately, with the income event |
| Wallet allocation | `split_allocation` | `user:available` | `wallet:{wallet_id}` | At execution commit (internal, settles instantly) |
| Beneficiary allocation | `split_allocation` | `user:available` | `system:provider_payable` | On provider confirmation; `void`ed on definitive failure |
| Remainder | — (no journal) | — | — | Stays in `user:available` |

Execution aggregation: `success` = all allocations succeeded; `partial` = ≥1 succeeded and the rest failed (terminal); `failed` = none succeeded; `pending` while any allocation is outstanding.

KYC tiers for disbursement limits (`PRD.md` rule 12) are **derived**, not stored: Tier 1 when the user's latest `kyc_verifications.status = 'approved'`, else Tier 0. Limits themselves are environment configuration (`UNVERIFIED_DISBURSEMENT_LIMIT_MINOR`, `VERIFIED_DISBURSEMENT_LIMIT_MINOR`), enforced per pay cycle over beneficiary allocations at execution validation.

Source of truth for state: `ledger_journals`/`ledger_entries` (money), `payment_attempts` (provider outcome), `split_executions`/`execution_allocations` (plan and outcome). `transactions` is a projection for display/history (see §3 `transactions`).

Deletion: user rows are never hard-deleted once posted ledger activity exists. Account closure sets `users.status = 'closed'`, revokes sessions, and anonymizes profile/PII fields; financial history (accounts, journals, entries, executions) is retained. This is enforced at the database level, not only in application code: `split_executions.user_id`, `accounts.owner_user_id`, `transactions.user_id` and `income_events.user_id` are `ON DELETE RESTRICT` in `database/schema.sql`, so a hard delete of a user with financial history fails loudly. Cascades apply only to non-financial children (sessions, notifications) and configuration (rules, beneficiaries, wallets) with no posted activity.

## 4. Relationships

- One user has many sessions, KYC records, wallets, beneficiaries, income events and split rules.
- One income event can have at most the intended execution(s) allowed by the pay-cycle policy.
- One split execution has many allocation rows.
- One allocation can have multiple payment attempts (for safe retry tracking).
- One transaction can be linked to an execution and payment attempt.
- One ledger journal has many ledger entries.
- Each ledger entry belongs to one account.
- One provider can send many webhook events; provider event IDs are deduplicated.

## 5. Indexes and constraints

- Unique user email (case-insensitive normalization recommended).
- Index all foreign keys used in joins.
- Index transaction history by `(user_id, created_at DESC)`.
- Index executions by `(user_id, created_at DESC)`.
- Unique provider webhook event `(provider, provider_event_id)`.
- Unique idempotency scope and execution cycle key.
- CHECK positive amounts and valid allocation-type fields.
- Restrict currency mixing within a journal.
- Enforce user ownership in application authorization checks.

## 6. Migration strategy

Use Alembic migrations. Create schema incrementally, review generated migrations, and test both upgrade and downgrade paths where feasible. Seed only non-sensitive sandbox/demo records.

Baseline procedure (v1.1 — resolves the `schema.sql` vs Alembic dual-ownership): `database/schema.sql` is a **development bootstrap only**; Alembic owns evolution. The first Alembic migration is a **baseline** whose contents equal `schema.sql`. Consequently: (1) a fresh database is created with `alembic upgrade head` (Docker users may instead apply `schema.sql` via compose init); (2) a database initialized from `schema.sql` must be brought under Alembic with `alembic stamp head` *before* any subsequent `upgrade` — never run the baseline against existing tables; (3) from then on, every schema change is an Alembic migration and `schema.sql` is regenerated/updated to match head for bootstrapping only. CI should assert an `upgrade head` database and a `schema.sql` database have identical schemas.
