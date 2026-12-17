import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.observability import flush_tracing, init_tracing

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
init_tracing()  # before any Anthropic client exists (see observability.py)

from app.routers import auth, digests, internal, preferences, tracking  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    flush_tracing()


app = FastAPI(title="Local Digest", version="0.1.0", lifespan=lifespan)
for r in (auth, preferences, digests, tracking, internal):
    app.include_router(r.router)


@app.get("/healthz", include_in_schema=False)
async def healthz() -> dict:
    return {"ok": True}
