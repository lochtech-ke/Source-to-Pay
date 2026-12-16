from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.v1.agents import router as agents_router
from backend.api.v1.audit import router as audit_router
from backend.api.v1.auth import router as auth_router
from backend.api.v1.authority import (
    approvals_router,
    consents_router,
    mandates_router,
    policies_router,
)
from backend.api.v1.invoices import router as invoices_router
from backend.api.v1.organisations import dept_router, org_router, user_router
from backend.api.v1.payments import (
    analytics_router,
    disputes_router,
    payments_router,
    recon_router,
    transactions_router,
)
from backend.api.v1.procurement import (
    grns_router,
    pos_router,
    requisitions_router,
    rfqs_router,
    suppliers_router,
)
from backend.api.v1.risk import router as risk_router
from backend.core.config import get_settings
from backend.core.errors import register_exception_handlers
from backend.core.security_middleware import SecurityHeadersAndRateLimitMiddleware


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.procura_app_name,
        version="0.1.0",
        description="Enterprise Agentic Procurement & Financial Transaction Infrastructure (MVP v1.0)",
        openapi_url=f"{settings.procura_api_prefix}/openapi.json",
        docs_url=f"{settings.procura_api_prefix}/docs",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(SecurityHeadersAndRateLimitMiddleware, max_requests_per_minute=600)

    register_exception_handlers(app)

    prefix = settings.procura_api_prefix
    app.include_router(auth_router, prefix=prefix)
    app.include_router(org_router, prefix=prefix)
    app.include_router(dept_router, prefix=prefix)
    app.include_router(user_router, prefix=prefix)
    app.include_router(agents_router, prefix=prefix)
    app.include_router(audit_router, prefix=prefix)
    app.include_router(mandates_router, prefix=prefix)
    app.include_router(consents_router, prefix=prefix)
    app.include_router(policies_router, prefix=prefix)
    app.include_router(approvals_router, prefix=prefix)
    app.include_router(suppliers_router, prefix=prefix)
    app.include_router(requisitions_router, prefix=prefix)
    app.include_router(rfqs_router, prefix=prefix)
    app.include_router(pos_router, prefix=prefix)
    app.include_router(grns_router, prefix=prefix)
    app.include_router(invoices_router, prefix=prefix)
    app.include_router(risk_router, prefix=prefix)
    app.include_router(transactions_router, prefix=prefix)
    app.include_router(payments_router, prefix=prefix)
    app.include_router(recon_router, prefix=prefix)
    app.include_router(disputes_router, prefix=prefix)
    app.include_router(analytics_router, prefix=prefix)

    @app.get("/health", tags=["system"])
    @app.get(f"{prefix}/health", tags=["system"])
    def health_check() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "procura-backend",
            "environment": settings.procura_env,
            "payment_adapter": settings.payment_adapter,
            "policy_mode": settings.policy_engine_mode,
        }

    return app


app = create_app()
