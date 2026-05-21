import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes.gap import router as gap_router

app = FastAPI(
    title="AI Quant Research Terminal",
    version="1.0.0",
    description="SEC filing gap detection and research analysis",
)

_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:3002")
_origins = [o.strip() for o in _raw.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(gap_router)


@app.get("/api/v1/health")
async def health():
    return {"status": "healthy", "version": "1.0.0"}
