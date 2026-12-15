"""Aggregates the /api/v1 routers."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    beneficiaries,
    executions,
    income,
    internal,
    kyc,
    operations,
    payments,
    split_rules,
    users,
    wallets,
    webhooks,
)

router = APIRouter()
router.include_router(auth.router)
router.include_router(users.router)
router.include_router(wallets.router)
router.include_router(beneficiaries.router)
router.include_router(income.router)
router.include_router(split_rules.router)
router.include_router(executions.router)
router.include_router(internal.router)
router.include_router(operations.router)
router.include_router(payments.router)
router.include_router(kyc.router)
router.include_router(webhooks.router)
