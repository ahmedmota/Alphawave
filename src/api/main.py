import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from src.api.rate_limit import limiter
from src.api.routes.gap import router as gap_router
from src.api.routes.ingest import router as ingest_router
from src.api.routes.reports import router as reports_router
from src.api.routes.research import router as research_router
from src.db.schema import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    missing = [
        k for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY")
        if not os.getenv(k, "").strip()
    ]
    if len(missing) == 2:
        raise RuntimeError(
            f"No LLM provider configured. Set at least one of: {', '.join(missing)}"
        )
    if missing:
        import warnings
        warnings.warn(f"LLM key not set: {missing[0]} — running on single provider only")

    init_db()
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title="AI Quant Research Terminal",
        version="1.0.0",
        description="SEC filing gap detection and research analysis",
        lifespan=lifespan,
    )

    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:3002")
    origins = [o.strip() for o in raw.split(",") if o.strip()]

    application.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization", "X-Internal-Secret"],
    )

    application.include_router(gap_router)
    application.include_router(ingest_router)
    application.include_router(research_router)
    application.include_router(reports_router)

    @application.get("/api/v1/health")
    async def health():
        return {"status": "healthy", "version": "1.0.0"}

    return application


app = create_app()
