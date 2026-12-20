"""Leadora API entry point."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import AppError, app_error_handler
from app.modules.auth.router import router as auth_router
from app.modules.icp.router import router as icp_router
from app.modules.leads.router import router as leads_router
from app.modules.contacts.router import router as contacts_router
from app.modules.campaigns.router import public as public_router
from app.modules.campaigns.router import router as campaigns_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.outreach.router import router as outreach_router
from app.modules.replies.router import router as replies_router
from app.modules.profile.router import router as profile_router
from app.modules.research.router import router as research_router

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(AppError, app_error_handler)


@app.middleware("http")
async def security_headers(request, call_next):
    """OWASP secure headers (security review, Dec 12)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Cache-Control", "no-store")
    return response

for r in (auth_router, profile_router, icp_router, leads_router, research_router, outreach_router,
          campaigns_router, replies_router, dashboard_router, public_router, contacts_router):
    app.include_router(r, prefix="/api/v1")


@app.on_event("startup")
def _start_jobs():
    try:
        from app.core.db import SessionLocal
        from app.core.recovery import recover_interrupted
        with SessionLocal() as db:
            recover_interrupted(db)
    except Exception:  # an old database without the tables must not stop the server
        pass
    if settings.run_scheduler:
        from app.jobs import start_scheduler
        start_scheduler()


@app.get("/health")
def health():
    return {"status": "ok"}
