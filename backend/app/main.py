"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.init_db import initialize_database
from app.db.session import SessionLocal
from app.jobs.scheduler import scheduler_service

configure_logging()


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        initialize_database(db)
    if settings.scheduler_enabled:
        scheduler_service.start()
    try:
        yield
    finally:
        if settings.scheduler_enabled:
            scheduler_service.shutdown()


app = FastAPI(
    title="Paper Hedge Fund Simulator",
    version="0.1.0",
    description=(
        "Educational multi-user paper trading platform for U.S. stocks and ETFs. "
        "AI suggestions are advisory only and must pass deterministic rules."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["health"])
async def healthcheck() -> dict[str, str]:
    return {"status": "ok", "mode": "paper-trading-only"}
