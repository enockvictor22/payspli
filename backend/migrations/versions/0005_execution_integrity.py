"""Scope execution idempotency keys per user and link transactions to allocations.

Revision ID: 0005
Revises: 0004
"""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column(
            "execution_allocation_id",
            sa.Uuid(),
            sa.ForeignKey("execution_allocations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "transactions_allocation_id_idx",
        "transactions",
        ["execution_allocation_id"],
    )

    op.drop_constraint(
        "split_executions_idempotency_key_key",
        "split_executions",
        type_="unique",
    )
    op.create_unique_constraint(
        "split_executions_user_idempotency_key",
        "split_executions",
        ["user_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "split_executions_user_idempotency_key",
        "split_executions",
        type_="unique",
    )
    op.create_unique_constraint(
        "split_executions_idempotency_key_key",
        "split_executions",
        ["idempotency_key"],
    )
    op.drop_index("transactions_allocation_id_idx", table_name="transactions")
    op.drop_column("transactions", "execution_allocation_id")
