"""Scheduled sends. Cloud Scheduler calls this daily with X-Cron-Secret."""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import DigestTrigger, User
from app.pipeline.run import create_digest, run_digest

log = logging.getLogger(__name__)
router = APIRouter(prefix="/internal", include_in_schema=False)


@router.post("/cron/weekly")
async def weekly(x_cron_secret: Annotated[str | None, Header()] = None) -> dict:
    s = get_settings()
    if not s.cron_secret or x_cron_secret != s.cron_secret.get_secret_value():
        raise HTTPException(403)
    weekday = datetime.now(UTC).weekday()
    async with SessionLocal() as session:
        users = (
            await session.scalars(
                select(User).where(
                    User.active, User.send_weekday == weekday, User.state.is_not(None)
                )
            )
        ).all()

    sem = asyncio.Semaphore(s.pipeline_concurrency)

    async def one(user: User) -> None:
        async with sem:
            digest = await create_digest(user, DigestTrigger.scheduled)
            await run_digest(digest.id, send=True)

    # Runs inside the request so Cloud Run keeps CPU allocated; set the service timeout high.
    await asyncio.gather(*(one(u) for u in users))
    log.info("weekly run: %d users", len(users))
    return {"users": len(users)}
