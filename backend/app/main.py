"""PaySplit FastAPI application entry point.

Run: uvicorn app.main:app --reload --port 8000 (from the backend/ directory)
"""

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api.errors import ApiError
from app.api.v1.router import router as api_v1_router
from app.config import get_settings
from app.security.rate_limit import limiter

settings = get_settings()

@asynccontextmanager
async def lifespan(app_: FastAPI):
    current_settings = get_settings()
    current_settings.validate_production_secrets()
    if current_settings.enable_scheduler:
        from app.scheduler.runner import shutdown_scheduler, start_scheduler

        start_scheduler()
        yield
        shutdown_scheduler()
    else:
        yield


app = FastAPI(title="PaySplit API", version="0.1.0", lifespan=lifespan)
app.state.limiter = limiter

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.exception_handler(ApiError)
async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.to_body())


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, _exc: RequestValidationError) -> JSONResponse:
    error = ApiError(400, "VALIDATION_ERROR", "The request payload is invalid.")
    return JSONResponse(status_code=400, content=error.to_body())


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(_request: Request, _exc: RateLimitExceeded) -> JSONResponse:
    error = ApiError(429, "RATE_LIMITED", "Too many requests; please retry shortly.")
    return JSONResponse(status_code=429, content=error.to_body())


@app.get("/", tags=["health"])
def root() -> dict[str, str]:
    """Service landing response (the user interface lives on the frontend app)."""
    return {
        "service": "PaySplit API",
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
        "api_base": "/api/v1",
        "frontend": settings.frontend_base_url,
    }


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """Unversioned root health check for platform probes (docs/API-Documentation.md §7)."""
    return {"status": "ok", "environment": settings.environment}


app.include_router(api_v1_router, prefix="/api/v1")
