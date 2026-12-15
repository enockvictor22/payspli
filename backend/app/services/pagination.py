"""Shared list pagination (docs/API-Documentation.md §1)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate(db: Session, stmt, limit: int, offset: int):
    """Return (rows, total) for a select statement with limit/offset applied."""
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.limit(limit).offset(offset)).all()
    return list(rows), int(total)
