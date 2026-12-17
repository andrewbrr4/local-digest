"""Digests: run on demand, poll status, inspect how candidates were scored, give feedback."""

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, Session
from app.models import Digest, DigestItem, DigestStatus, DigestTrigger, Feedback, FeedbackSignal
from app.pipeline.run import create_digest, run_in_background

router = APIRouter(prefix="/api/digests", tags=["digests"])


class RunRequest(BaseModel):
    send_email: bool = False


class DigestSummary(BaseModel):
    id: uuid.UUID
    trigger: DigestTrigger
    status: DigestStatus
    progress: str
    subject: str | None
    window_start: date
    window_end: date
    emailed: bool
    created_at: datetime
    completed_at: datetime | None


class Candidate(BaseModel):
    item_id: uuid.UUID
    title: str
    url: str
    source: str
    category: str
    found_by: str
    score: float
    reason: str
    included: bool
    rank: int | None
    blurb: str | None
    feedback: Literal["up", "down"] | None


class DigestDetail(DigestSummary):
    intro: str | None
    error: str | None
    candidates: list[Candidate]


def _summary(d: Digest) -> DigestSummary:
    return DigestSummary.model_validate(d, from_attributes=True)


@router.post("/run", status_code=202)
async def run_now(body: RunRequest, user: CurrentUser, session: Session) -> DigestSummary:
    if not user.area_key:
        raise HTTPException(422, "Add your address first.")
    busy = await session.scalar(
        select(Digest.id).where(
            Digest.user_id == user.id,
            Digest.status.in_([DigestStatus.pending, DigestStatus.running]),
        )
    )
    if busy:
        raise HTTPException(409, "A digest is already running.")
    digest = await create_digest(user, DigestTrigger.manual)
    run_in_background(digest.id, send=body.send_email)
    return _summary(digest)


@router.get("")
async def list_digests(user: CurrentUser, session: Session) -> list[DigestSummary]:
    rows = await session.scalars(
        select(Digest).where(Digest.user_id == user.id).order_by(Digest.created_at.desc()).limit(30)
    )
    return [_summary(d) for d in rows]


async def _owned(session, user, digest_id: uuid.UUID) -> Digest:
    digest = await session.scalar(
        select(Digest)
        .where(Digest.id == digest_id, Digest.user_id == user.id)
        .options(selectinload(Digest.candidates).joinedload(DigestItem.item))
    )
    if not digest:
        raise HTTPException(404, "Not found")
    return digest


@router.get("/{digest_id}")
async def get_digest(digest_id: uuid.UUID, user: CurrentUser, session: Session) -> DigestDetail:
    digest = await _owned(session, user, digest_id)
    fb = {
        f.item_id: f.signal.value
        for f in await session.scalars(
            select(Feedback)
            .where(
                Feedback.user_id == user.id,
                Feedback.signal.in_([FeedbackSignal.up, FeedbackSignal.down]),
            )
            .order_by(Feedback.created_at)
        )
    }
    cands = sorted(
        digest.candidates,
        key=lambda c: (not c.included, c.rank if c.rank is not None else 0, -c.score),
    )
    return DigestDetail(
        **_summary(digest).model_dump(),
        intro=digest.intro,
        error=digest.error,
        candidates=[
            Candidate(
                item_id=c.item_id,
                title=c.item.title,
                url=c.item.url,
                source=c.item.source,
                category=c.item.category,
                found_by=c.item.found_by,
                score=round(c.score, 2),
                reason=c.reason,
                included=c.included,
                rank=c.rank,
                blurb=c.blurb,
                feedback=fb.get(c.item_id),
            )
            for c in cands
        ],
    )


@router.get("/{digest_id}/html", response_class=HTMLResponse)
async def digest_html(digest_id: uuid.UUID, user: CurrentUser, session: Session) -> str:
    digest = await _owned(session, user, digest_id)
    return digest.html or "<p>Not ready yet.</p>"


class FeedbackIn(BaseModel):
    item_id: uuid.UUID
    signal: Literal["up", "down"]


@router.post("/{digest_id}/feedback")
async def give_feedback(
    digest_id: uuid.UUID, body: FeedbackIn, user: CurrentUser, session: Session
) -> dict:
    await _owned(session, user, digest_id)
    session.add(
        Feedback(
            user_id=user.id,
            item_id=body.item_id,
            digest_id=digest_id,
            signal=FeedbackSignal(body.signal),
        )
    )
    await session.commit()
    return {"ok": True}
