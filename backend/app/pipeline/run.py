"""Digest orchestration: search → shortlist → compose → render → (email).

One trace per digest in Langfuse (name "digest-run", session = digest id, user = user id).
"""

import asyncio
import logging
import traceback
import uuid
from datetime import UTC, date, datetime, timedelta

from langfuse import observe, propagate_attributes
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db import SessionLocal
from app.email.render import render_digest, render_empty
from app.email.send import send_email
from app.models import Digest, DigestItem, DigestStatus, DigestTrigger, User
from app.observability import current_trace_id, flush_tracing
from app.pipeline.compose import compose
from app.pipeline.search import ensure_area_items, run_personal_searches
from app.pipeline.shortlist import shortlist

log = logging.getLogger(__name__)

# Keep references so background tasks aren't garbage-collected mid-run.
_background: set[asyncio.Task] = set()


def current_window(today: date | None = None) -> tuple[date, date]:
    """The fixed window: the last N days ending today (UTC)."""
    end = today or datetime.now(UTC).date()
    return end - timedelta(days=get_settings().digest_window_days), end


async def create_digest(user: User, trigger: DigestTrigger) -> Digest:
    start, end = current_window()
    async with SessionLocal() as session:
        digest = Digest(
            user_id=user.id,
            trigger=trigger,
            window_start=start,
            window_end=end,
            prefs_version=user.prefs_version,
        )
        session.add(digest)
        await session.commit()
        return digest


def run_in_background(digest_id: uuid.UUID, *, send: bool) -> None:
    task = asyncio.create_task(run_digest(digest_id, send=send))
    _background.add(task)
    task.add_done_callback(_background.discard)


async def _progress(session, digest: Digest, msg: str) -> None:
    digest.progress = msg
    await session.commit()


async def run_digest(digest_id: uuid.UUID, *, send: bool) -> None:
    async with SessionLocal() as session:
        digest = await session.get(Digest, digest_id)
        assert digest
        user = await session.scalar(
            select(User).where(User.id == digest.user_id).options(selectinload(User.saved_searches))
        )
        assert user
        with propagate_attributes(
            user_id=str(user.id),
            session_id=str(digest.id),
            tags=[digest.trigger.value],
            metadata={"area_key": user.area_key or "", "prefs_version": str(user.prefs_version)},
        ):
            try:
                await _run(session, digest, user, send=send)
            except Exception as e:
                log.exception("digest %s failed", digest_id)
                await session.rollback()
                digest.status = DigestStatus.failed
                digest.error = f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=5)}"
                digest.progress = "Failed"
                await session.commit()
            finally:
                flush_tracing()


@observe(name="digest-run")
async def _run(session, digest: Digest, user: User, *, send: bool) -> None:
    digest.status = DigestStatus.running
    digest.trace_id = current_trace_id()
    if not user.area_key:
        raise ValueError("Set your address before running a digest.")

    await _progress(session, digest, f"Searching what's new around {user.area_label}")

    # Area + personal searches run concurrently; an AsyncSession can't be shared across
    # concurrent tasks, so the area search gets its own.
    async def area() -> None:
        async with SessionLocal() as area_session:
            await ensure_area_items(area_session, user, digest.window_start, digest.window_end)

    await asyncio.gather(
        area(), run_personal_searches(session, user, digest.window_start, digest.window_end)
    )

    await _progress(session, digest, "Picking what's worth your time")
    picks, scored = await shortlist(session, user, digest.window_end)
    rank = {id(p): i for i, p in enumerate(picks)}

    if picks:
        await _progress(session, digest, "Writing your digest")
        composed = await compose(user, picks)
        digest.subject = composed.subject
        digest.intro = composed.intro
        digest.html = render_digest(
            user=user,
            digest_id=digest.id,
            composed=composed,
            picks=picks,
            window_end=digest.window_end,
        )
        blurbs = {id(p): b for p, b in zip(picks, composed.blurbs, strict=True)}
    else:
        digest.subject = f"A quiet week in {user.area_label}"
        digest.html = render_empty(user=user, window_end=digest.window_end)
        blurbs = {}

    session.add_all(
        DigestItem(
            digest_id=digest.id,
            item_id=x.item.id,
            score=x.final,
            reason=x.reason,
            included=id(x) in rank,
            rank=rank.get(id(x)),
            blurb=blurbs.get(id(x)),
        )
        for x in scored
    )

    if send:
        await _progress(session, digest, "Sending")
        await send_email(to=user.email, subject=digest.subject, html=digest.html)
        digest.emailed = True

    digest.status = DigestStatus.complete
    digest.progress = "Done"
    digest.completed_at = datetime.now(UTC)
    await session.commit()
