"""Burette backend — FastAPI entrypoint.

Phase 1: skeleton + DB health. Routes for discovery/process/candidates land in Phase 6.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import db
from app.api.preprocess import router as preprocess_router
from app.api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.disconnect()


app = FastAPI(title="Burette API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
app.include_router(preprocess_router)


@app.get("/health")
async def health():
    """Liveness + DB connectivity check."""
    async with db.acquire() as conn:
        one = await conn.fetchval("SELECT 1")
        companies = await conn.fetchval("SELECT count(*) FROM company")
        events = await conn.fetchval("SELECT count(*) FROM event")
    return {
        "status": "ok",
        "db": one == 1,
        "companies": companies,
        "events": events,
    }
