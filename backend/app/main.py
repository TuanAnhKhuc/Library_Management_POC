import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.admin_users import router as admin_users_router
from app.api.audit_log import router as audit_log_router
from app.api.auth import router as auth_router
from app.api.auth_oidc import router as auth_oidc_router
from app.api.bulk_import import router as bulk_import_router
from app.api.catalog_authors import router as catalog_authors_router
from app.api.catalog_categories import router as catalog_categories_router
from app.api.catalog_copies import router as catalog_copies_router
from app.api.catalog_digital_resources import router as catalog_digital_resources_router
from app.api.catalog_items import router as catalog_items_router
from app.api.catalog_stats import router as catalog_stats_router
from app.api.loans import router as loans_router
from app.api.members import router as members_router
from app.api.metadata_extraction import router as metadata_extraction_router
from app.api.reservations import router as reservations_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.rate_limit import limiter
from app.deps import get_db
from app.services import storage
from app.services.storage import ensure_bucket

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_bucket()
    yield


app = FastAPI(title="Library POC API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

register_exception_handlers(app)

app.include_router(auth_router)
app.include_router(auth_oidc_router)
app.include_router(catalog_authors_router)
app.include_router(catalog_categories_router)
app.include_router(bulk_import_router)
app.include_router(catalog_items_router)
app.include_router(catalog_copies_router)
app.include_router(catalog_digital_resources_router)
app.include_router(catalog_stats_router)
app.include_router(loans_router)
app.include_router(reservations_router)
app.include_router(members_router)
app.include_router(admin_users_router)
app.include_router(audit_log_router)
app.include_router(metadata_extraction_router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> JSONResponse:
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"

    checks["storage"] = "ok" if storage.ping() else "error"

    is_healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(
        status_code=200 if is_healthy else 503,
        content={"status": "ok" if is_healthy else "degraded", "checks": checks},
    )
