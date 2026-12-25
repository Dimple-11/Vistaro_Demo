from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.auth import limiter, router as auth_router
from app.api.billing import router as billing_router
from app.api.dashboard import router as dashboard_router
from app.api.dream import router as dream_router
from app.api.engagement import router as engagement_router
from app.api.leads import router as leads_router
from app.api.lens import router as lens_router
from app.api.memory import router as memory_router
from app.api.ops import router as ops_router
from app.api.orbit import router as orbit_router
from app.api.pilot import router as pilot_router
from app.api.sentinel import router as sentinel_router
from app.api.store import router as store_router
from app.api.workspaces import router as workspaces_router
from app.core.config import settings
from app.core.products import PRODUCTS, TAGLINE

app = FastAPI(
    title="Vistaro API",
    description="AI-powered business operating ecosystem API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health() -> dict:
    return {"status": "ok", "demo_mode": settings.DEMO_MODE}


@app.get("/api/products", tags=["System"])
def list_products() -> dict:
    return {"tagline": TAGLINE, "products": PRODUCTS}


app.include_router(auth_router, prefix="/api")
app.include_router(billing_router, prefix="/api")
app.include_router(dashboard_router, prefix="/api")
app.include_router(workspaces_router, prefix="/api")
app.include_router(sentinel_router, prefix="/api")
app.include_router(memory_router, prefix="/api")
app.include_router(orbit_router, prefix="/api")
app.include_router(lens_router, prefix="/api")
app.include_router(dream_router, prefix="/api")
app.include_router(leads_router, prefix="/api")
app.include_router(store_router, prefix="/api")
app.include_router(engagement_router, prefix="/api")
app.include_router(ops_router, prefix="/api")
app.include_router(pilot_router, prefix="/api")
