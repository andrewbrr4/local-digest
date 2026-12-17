"""Request dependencies: DB session and the signed-in user."""

import uuid
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.db import get_session
from app.models import User
from app.tokens import unsign

SESSION_COOKIE = "ld_session"

Session = Annotated[AsyncSession, Depends(get_session)]


async def current_user(
    session: Session, ld_session: Annotated[str | None, Cookie()] = None
) -> User:
    if not ld_session:
        raise HTTPException(401, "Not signed in")
    max_age = get_settings().session_max_age_days * 86400
    payload = unsign("session", ld_session, max_age)
    if not payload:
        raise HTTPException(401, "Session expired")
    user = await session.scalar(
        select(User)
        .where(User.id == uuid.UUID(payload["u"]))
        .options(selectinload(User.saved_searches))
    )
    if not user:
        raise HTTPException(401, "Unknown user")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
