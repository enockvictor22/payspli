-- PaySplit seed data (local/sandbox bootstrap only)
-- Non-sensitive records only (docs/Database-Design.md §6): the system ledger
-- accounts from docs/System-Architecture.md. No login credentials, provider
-- keys or identity data are seeded — create users through the API.
-- Safe to run repeatedly: existing rows are left untouched.

INSERT INTO accounts (owner_user_id, account_code, account_type, currency, status) VALUES
    (NULL, 'system:clearing',         'system', 'NGN', 'active'),
    (NULL, 'system:provider_payable', 'system', 'NGN', 'active'),
    (NULL, 'system:suspense',         'system', 'NGN', 'active')
ON CONFLICT (account_code, currency) WHERE owner_user_id IS NULL DO NOTHING;
