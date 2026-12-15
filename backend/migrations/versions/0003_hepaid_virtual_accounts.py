"""Track HePaid virtual accounts and consent without retaining identity numbers.

Revision ID: 0003
Revises: 0002
"""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hepaid_virtual_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("income_source_id", sa.Uuid(), nullable=False),
        sa.Column("provider_reference", sa.Text(), nullable=False),
        sa.Column("provider_account_id", sa.Text(), nullable=True),
        sa.Column("account_name", sa.Text(), nullable=True),
        sa.Column("accounts", sa.JSON(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False, server_default="NGN"),
        sa.Column("status", sa.Text(), nullable=False, server_default="provisioning"),
        sa.Column("identity_type", sa.Text(), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status IN ('provisioning', 'active', 'failed', 'inactive')",
            name="hepaid_virtual_accounts_status_check",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["income_source_id"], ["income_sources.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="hepaid_virtual_accounts_user_key"),
        sa.UniqueConstraint("income_source_id"),
        sa.UniqueConstraint("provider_reference"),
        sa.UniqueConstraint("provider_account_id"),
    )


def downgrade() -> None:
    op.drop_table("hepaid_virtual_accounts")
