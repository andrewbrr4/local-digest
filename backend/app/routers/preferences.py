"""The signed-in user's address + preferences, and the saved searches derived from them."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.deps import CurrentUser, Session
from app.geo import GeocodeError, geocode
from app.models import Scope
from app.topics import TOPIC_KEYS, TOPICS, Topic

router = APIRouter(prefix="/api", tags=["preferences"])


class SavedSearchOut(BaseModel):
    kind: Literal["query", "site"]
    value: str
    rationale: str


class Preferences(BaseModel):
    email: str
    address: str | None
    area_label: str | None
    scope: Scope
    topics: list[str]
    interests: str
    avoid: str
    send_weekday: int
    active: bool
    saved_searches: list[SavedSearchOut]
    searches_stale: bool = Field(
        description="True when preferences changed since searches were planned; "
        "they'll be re-planned on the next run."
    )


class PreferencesUpdate(BaseModel):
    address: str | None = None
    scope: Scope | None = None
    topics: list[str] | None = None
    interests: str | None = Field(default=None, max_length=2000)
    avoid: str | None = Field(default=None, max_length=1000)
    send_weekday: int | None = Field(default=None, ge=0, le=6)
    active: bool | None = None


def _out(user) -> Preferences:
    current = [s for s in user.saved_searches if s.prefs_version == user.prefs_version]
    return Preferences(
        email=user.email,
        address=user.address,
        area_label=user.area_label if user.area_key else None,
        scope=user.scope,
        topics=user.topics,
        interests=user.interests,
        avoid=user.avoid,
        send_weekday=user.send_weekday,
        active=user.active,
        saved_searches=[
            SavedSearchOut(kind=s.kind.value, value=s.value, rationale=s.rationale) for s in current
        ],
        searches_stale=not current,
    )


@router.get("/topics")
async def topics() -> list[Topic]:
    return TOPICS


@router.get("/preferences")
async def get_preferences(user: CurrentUser) -> Preferences:
    return _out(user)


@router.patch("/preferences")
async def update_preferences(
    body: PreferencesUpdate, user: CurrentUser, session: Session
) -> Preferences:
    changed_search_inputs = False

    if body.address is not None and body.address.strip() != (user.address or ""):
        try:
            place = await geocode(body.address)
        except GeocodeError as e:
            raise HTTPException(422, str(e)) from e
        user.address = place.matched_address
        user.lat, user.lng = place.lat, place.lng
        user.city, user.county, user.state, user.zip = (
            place.city,
            place.county,
            place.state,
            place.zip,
        )
        changed_search_inputs = True

    if body.topics is not None:
        unknown = set(body.topics) - TOPIC_KEYS
        if unknown:
            raise HTTPException(422, f"Unknown topics: {sorted(unknown)}")
    for field in ("scope", "topics", "interests", "avoid"):
        value = getattr(body, field)
        if value is not None and value != getattr(user, field):
            setattr(user, field, value)
            changed_search_inputs = True
    if body.send_weekday is not None:
        user.send_weekday = body.send_weekday
    if body.active is not None:
        user.active = body.active

    if changed_search_inputs:
        user.prefs_version += 1
    await session.commit()
    await session.refresh(user, ["saved_searches"])
    return _out(user)
