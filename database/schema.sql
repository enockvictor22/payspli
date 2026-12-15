-- PaySplit PostgreSQL schema (bootstrap)
-- Source of truth for the design: docs/Database-Design.md
-- This file bootstraps local Docker databases (see docker-compose.yml).
-- The production schema evolves through Alembic migrations in backend/migrations/;
-- keep the two in step when models change.
--
-- Principles (docs/Database-Design.md):
--   * UUID primary keys, UTC `timestamptz` timestamps
--   * Money as integer minor units (kobo for NGN) with an explicit currency code
--   * Foreign keys, unique constraints and CHECKs enforce integrity
--   * Posted ledger entries are immutable (enforced by the ledger service)

CREATE TABLE users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    email_verified_at TIMESTAMPTZ,
    country_code  CHAR(2) NOT NULL DEFAULT 'NG',
    status        TEXT NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'suspended', 'closed')),
    -- Pay-cycle derivation/scheduling timezone (Database-Design.md §3 users).
    timezone      TEXT NOT NULL DEFAULT 'Africa/Lagos',
    pay_day       INTEGER NOT NULL DEFAULT 1 CHECK (pay_day BETWEEN 1 AND 28),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Case-insensitive email uniqueness.
CREATE UNIQUE INDEX users_email_lower_idx ON users (lower(email));

CREATE TABLE sessions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    -- Only the hash of the rotating refresh token is stored (docs v1.1).
    refresh_token_hash TEXT NOT NULL UNIQUE,
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked_at  TIMESTAMPTZ,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE otp_challenges (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    code_hash   TEXT NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ,
    attempts    INTEGER NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX otp_challenges_user_created_idx ON otp_challenges (user_id, created_at DESC);

CREATE TABLE kyc_verifications (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id            UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    provider           TEXT NOT NULL,
    -- Null where the provider has not issued a reference yet.
    provider_reference TEXT UNIQUE,
    status             TEXT NOT NULL DEFAULT 'not_started'
                       CHECK (status IN ('not_started', 'pending', 'in_review', 'approved', 'rejected', 'requires_action')),
    country_code       CHAR(2) NOT NULL DEFAULT 'NG',
    submitted_at       TIMESTAMPTZ,
    verified_at        TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE income_sources (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    provider          TEXT NOT NULL,
    display_name      TEXT NOT NULL,
    external_reference TEXT,
    status            TEXT NOT NULL DEFAULT 'active',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE hepaid_virtual_accounts (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    income_source_id    UUID NOT NULL UNIQUE REFERENCES income_sources (id) ON DELETE CASCADE,
    provider_reference  TEXT NOT NULL UNIQUE,
    provider_account_id TEXT UNIQUE,
    account_name        TEXT,
    accounts            JSON NOT NULL DEFAULT '[]',
    currency            CHAR(3) NOT NULL DEFAULT 'NGN',
    status              TEXT NOT NULL DEFAULT 'provisioning'
                        CHECK (status IN ('provisioning', 'active', 'failed', 'inactive')),
    identity_type       TEXT,
    consent_at          TIMESTAMPTZ NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT hepaid_virtual_accounts_user_key UNIQUE (user_id)
);

CREATE TABLE income_events (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- RESTRICT: financial history is retained after account closure (Database-Design.md §3A).
    user_id            UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    pay_cycle_key      TEXT NOT NULL,
    income_source_id   UUID REFERENCES income_sources (id) ON DELETE SET NULL,
    amount_minor       BIGINT NOT NULL CHECK (amount_minor > 0),
    currency           CHAR(3) NOT NULL DEFAULT 'NGN',
    status             TEXT NOT NULL DEFAULT 'recorded',
    received_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- True for sandbox-simulated events; no real money moves (README.md).
    is_simulated       BOOLEAN NOT NULL DEFAULT FALSE,
    external_reference TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE wallets (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    currency   CHAR(3) NOT NULL DEFAULT 'NGN',
    status     TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE beneficiaries (
    id                             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                        UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    display_name                   TEXT NOT NULL,
    beneficiary_type               TEXT NOT NULL,
    provider                       TEXT NOT NULL,
    -- Opaque/encrypted destination reference; never raw payout credentials.
    protected_destination_reference TEXT,
    status                         TEXT NOT NULL DEFAULT 'active'
                                   CHECK (status IN ('active', 'inactive')),
    created_at                     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE split_rules (
    id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                   UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name                      TEXT NOT NULL,
    destination_type          TEXT NOT NULL CHECK (destination_type IN ('wallet', 'beneficiary')),
    -- Polymorphic destination (wallet or beneficiary); ownership is enforced
    -- by the application layer, per docs/Database-Design.md.
    destination_id            UUID NOT NULL,
    allocation_type           TEXT NOT NULL CHECK (allocation_type IN ('fixed', 'percentage')),
    fixed_amount_minor        BIGINT CHECK (fixed_amount_minor IS NULL OR fixed_amount_minor > 0),
    percentage_basis_points   INTEGER CHECK (percentage_basis_points IS NULL
                                             OR percentage_basis_points BETWEEN 1 AND 10000),
    priority                  INTEGER NOT NULL DEFAULT 0,
    is_active                 BOOLEAN NOT NULL DEFAULT TRUE,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT split_rules_allocation_shape CHECK (
        (allocation_type = 'fixed'
            AND fixed_amount_minor IS NOT NULL
            AND percentage_basis_points IS NULL)
        OR
        (allocation_type = 'percentage'
            AND percentage_basis_points IS NOT NULL
            AND fixed_amount_minor IS NULL)
    )
);

CREATE TABLE split_executions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    income_event_id     UUID NOT NULL REFERENCES income_events (id) ON DELETE RESTRICT,
    pay_cycle_key       TEXT NOT NULL,
    idempotency_key     TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft', 'pending', 'partial', 'success', 'failed')),
    total_income_minor    BIGINT NOT NULL CHECK (total_income_minor >= 0),
    total_allocated_minor BIGINT NOT NULL DEFAULT 0 CHECK (total_allocated_minor >= 0),
    remaining_minor       BIGINT NOT NULL DEFAULT 0 CHECK (remaining_minor >= 0),
    currency            CHAR(3) NOT NULL DEFAULT 'NGN',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- One execution per user + pay cycle, and per-user idempotency keys.
    CONSTRAINT split_executions_user_cycle_key UNIQUE (user_id, pay_cycle_key),
    CONSTRAINT split_executions_user_idempotency_key UNIQUE (user_id, idempotency_key)
);

CREATE TABLE execution_allocations (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    execution_id           UUID NOT NULL REFERENCES split_executions (id) ON DELETE CASCADE,
    split_rule_id          UUID REFERENCES split_rules (id) ON DELETE SET NULL,
    destination_type       TEXT NOT NULL,
    destination_id         UUID NOT NULL,
    planned_amount_minor   BIGINT NOT NULL CHECK (planned_amount_minor >= 0),
    actual_amount_minor    BIGINT CHECK (actual_amount_minor IS NULL OR actual_amount_minor >= 0),
    status                 TEXT NOT NULL DEFAULT 'pending'
                           CHECK (status IN ('pending', 'success', 'failed')),
    failure_code           TEXT,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE payment_attempts (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    execution_allocation_id  UUID REFERENCES execution_allocations (id) ON DELETE SET NULL,
    provider                 TEXT NOT NULL,
    provider_reference       TEXT UNIQUE,
    idempotency_key          TEXT UNIQUE,
    amount_minor             BIGINT NOT NULL CHECK (amount_minor > 0),
    currency                 CHAR(3) NOT NULL DEFAULT 'NGN',
    status                   TEXT NOT NULL DEFAULT 'pending'
                             CHECK (status IN ('pending', 'success', 'failed')),
    attempt_number           INTEGER NOT NULL DEFAULT 1 CHECK (attempt_number > 0),
    failure_code             TEXT,
    provider_status          TEXT,
    reconciled_at            TIMESTAMPTZ,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE transactions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id                 UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    execution_id            UUID REFERENCES split_executions (id) ON DELETE SET NULL,
    execution_allocation_id UUID REFERENCES execution_allocations (id) ON DELETE SET NULL,
    payment_attempt_id      UUID REFERENCES payment_attempts (id) ON DELETE SET NULL,
    type                    TEXT NOT NULL,
    amount_minor            BIGINT NOT NULL CHECK (amount_minor >= 0),
    currency                CHAR(3) NOT NULL DEFAULT 'NGN',
    -- User-facing projection of executions/payment_attempts; never edited independently.
    status                  TEXT NOT NULL
                            CHECK (status IN ('pending', 'success', 'failed', 'retrying')),
    description             TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE accounts (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id  UUID REFERENCES users (id) ON DELETE RESTRICT,
    account_code   TEXT NOT NULL,
    account_type   TEXT NOT NULL,
    currency       CHAR(3) NOT NULL DEFAULT 'NGN',
    status         TEXT NOT NULL DEFAULT 'active',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT accounts_owner_code_currency_key UNIQUE (owner_user_id, account_code, currency)
);
-- System accounts have a null owner, and PostgreSQL treats nulls as distinct
-- in the constraint above; guard their codes with a partial unique index.
CREATE UNIQUE INDEX accounts_system_code_currency_idx
    ON accounts (account_code, currency) WHERE owner_user_id IS NULL;

CREATE TABLE ledger_journals (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    execution_id    UUID REFERENCES split_executions (id) ON DELETE SET NULL,
    transaction_id  UUID REFERENCES transactions (id) ON DELETE SET NULL,
    journal_type    TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'draft'
                    CHECK (status IN ('draft', 'posted', 'reversed', 'void')),
    idempotency_key TEXT UNIQUE,
    posted_at       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE ledger_entries (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    journal_id   UUID NOT NULL REFERENCES ledger_journals (id) ON DELETE RESTRICT,
    account_id   UUID NOT NULL REFERENCES accounts (id) ON DELETE RESTRICT,
    entry_side   TEXT NOT NULL CHECK (entry_side IN ('debit', 'credit')),
    amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
    currency     CHAR(3) NOT NULL DEFAULT 'NGN',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE webhook_events (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider            TEXT NOT NULL,
    provider_event_id   TEXT NOT NULL,
    event_type          TEXT,
    -- SHA-256 hex digest of the raw payload; the raw payload is never stored.
    payload_reference   TEXT,
    -- Allowlisted redacted fields only; purged 90 days after receipt.
    redacted_payload    JSONB,
    signature_verified  BOOLEAN NOT NULL DEFAULT FALSE,
    processing_status   TEXT NOT NULL DEFAULT 'received',
    received_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at        TIMESTAMPTZ,
    CONSTRAINT webhook_events_provider_event_key UNIQUE (provider, provider_event_id)
);

CREATE TABLE notifications (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    type       TEXT NOT NULL,
    title      TEXT NOT NULL,
    body       TEXT,
    read_at    TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_logs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID REFERENCES users (id) ON DELETE SET NULL,
    action      TEXT NOT NULL,
    entity_type TEXT,
    entity_id   UUID,
    metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE idempotency_records (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id           UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    idempotency_key   TEXT NOT NULL,
    request_hash      TEXT NOT NULL,
    response_reference TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT idempotency_records_user_key UNIQUE (user_id, idempotency_key)
);

-- Indexes for the access patterns in docs/Database-Design.md §5.
CREATE INDEX sessions_user_id_idx ON sessions (user_id);
CREATE INDEX kyc_verifications_user_id_idx ON kyc_verifications (user_id);
CREATE INDEX income_events_user_received_idx ON income_events (user_id, received_at DESC);
CREATE INDEX income_events_user_cycle_idx ON income_events (user_id, pay_cycle_key);
CREATE UNIQUE INDEX income_events_external_reference_unique_idx
    ON income_events (external_reference) WHERE external_reference IS NOT NULL;
CREATE INDEX wallets_user_id_idx ON wallets (user_id);
CREATE INDEX beneficiaries_user_id_idx ON beneficiaries (user_id);
CREATE INDEX split_rules_user_priority_idx ON split_rules (user_id, priority);
CREATE INDEX split_executions_user_created_idx ON split_executions (user_id, created_at DESC);
CREATE INDEX execution_allocations_execution_id_idx ON execution_allocations (execution_id);
CREATE INDEX payment_attempts_allocation_idx ON payment_attempts (execution_allocation_id);
CREATE INDEX transactions_user_created_idx ON transactions (user_id, created_at DESC);
CREATE INDEX transactions_allocation_id_idx ON transactions (execution_allocation_id);
CREATE INDEX ledger_entries_journal_id_idx ON ledger_entries (journal_id);
CREATE INDEX notifications_user_created_idx ON notifications (user_id, created_at DESC);
CREATE INDEX audit_logs_user_created_idx ON audit_logs (user_id, created_at DESC);
