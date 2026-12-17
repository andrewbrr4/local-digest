"""Database schema (SQLAlchemy 2 typed ORM). Migrations live in backend/migrations (Alembic)."""

import enum
import uuid
from datetime import date, datetime
from typing import ClassVar

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {dict: JSON, list: JSON}


def _uuid() -> uuid.UUID:
    return uuid.uuid7()


class Scope(enum.StrEnum):
    """How far afield to look. One of the spec's open questions, so it's a per-user knob."""

    neighborhood = "neighborhood"
    city = "city"
    county = "county"


class SearchKind(enum.StrEnum):
    query = "query"  # a web search query
    site = "site"  # a website to check (searched with a site: restriction)


class DigestStatus(enum.StrEnum):
    pending = "pending"
    running = "running"
    complete = "complete"
    failed = "failed"


class DigestTrigger(enum.StrEnum):
    scheduled = "scheduled"
    manual = "manual"


class FeedbackSignal(enum.StrEnum):
    up = "up"
    down = "down"
    click = "click"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Location (resolved from the free-text address by app/geo.py)
    address: Mapped[str | None] = mapped_column(Text)
    lat: Mapped[float | None] = mapped_column(Float)
    lng: Mapped[float | None] = mapped_column(Float)
    neighborhood: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(200))
    county: Mapped[str | None] = mapped_column(String(200))
    state: Mapped[str | None] = mapped_column(String(50))
    zip: Mapped[str | None] = mapped_column(String(10))
    scope: Mapped[Scope] = mapped_column(Enum(Scope, native_enum=False), default=Scope.city)

    # Preferences
    topics: Mapped[list] = mapped_column(default=list)  # picked from app/topics.py
    interests: Mapped[str] = mapped_column(Text, default="")  # free text, MorningMail-style
    avoid: Mapped[str] = mapped_column(Text, default="")  # "skip national politics", etc.
    send_weekday: Mapped[int] = mapped_column(Integer, default=6)  # 0=Mon … 6=Sun
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Bumped whenever preferences change; saved searches are regenerated when stale.
    prefs_version: Mapped[int] = mapped_column(Integer, default=1)

    saved_searches: Mapped[list[SavedSearch]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    @property
    def area_key(self) -> str | None:
        """Users with the same area_key share area-wide searches."""
        if not self.state:
            return None
        if self.scope == Scope.county and self.county:
            return f"{self.state}:county:{self.county}".lower()
        if self.city:
            return f"{self.state}:city:{self.city}".lower()
        return None

    @property
    def area_label(self) -> str:
        if self.scope == Scope.county and self.county:
            return f"{self.county}, {self.state}"
        if self.scope == Scope.neighborhood and self.neighborhood and self.city:
            return f"{self.neighborhood}, {self.city}, {self.state}"
        return f"{self.city}, {self.state}" if self.city else (self.address or "")


class SavedSearch(Base):
    """Per-user searches derived from preferences, stored so we don't re-plan every week."""

    __tablename__ = "saved_searches"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[SearchKind] = mapped_column(Enum(SearchKind, native_enum=False))
    value: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text, default="")
    prefs_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped[User] = relationship(back_populates="saved_searches")


class Item(Base):
    """One candidate piece of local news found by a search.

    user_id is NULL for area-wide items (shared by everyone with that area_key).
    """

    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("url", "area_key", "window_end", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    area_key: Mapped[str] = mapped_column(String(300), index=True)
    window_end: Mapped[date] = mapped_column(Date, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    why_it_matters: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(300), default="")
    category: Mapped[str] = mapped_column(String(100), default="other")
    published: Mapped[str | None] = mapped_column(String(50))
    found_by: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AreaSearchRun(Base):
    """Marks that the shared area search ran for (area_key, window_end), so later users reuse it."""

    __tablename__ = "area_search_runs"

    area_key: Mapped[str] = mapped_column(String(300), primary_key=True)
    window_end: Mapped[date] = mapped_column(Date, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Digest(Base):
    __tablename__ = "digests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    trigger: Mapped[DigestTrigger] = mapped_column(Enum(DigestTrigger, native_enum=False))
    status: Mapped[DigestStatus] = mapped_column(
        Enum(DigestStatus, native_enum=False), default=DigestStatus.pending
    )
    progress: Mapped[str] = mapped_column(String(200), default="Queued")
    window_start: Mapped[date] = mapped_column(Date)
    window_end: Mapped[date] = mapped_column(Date)
    prefs_version: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str | None] = mapped_column(Text)
    intro: Mapped[str | None] = mapped_column(Text)
    html: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    trace_id: Mapped[str | None] = mapped_column(String(64))
    emailed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    candidates: Mapped[list[DigestItem]] = relationship(
        back_populates="digest", cascade="all, delete-orphan", order_by="DigestItem.rank"
    )


class DigestItem(Base):
    """Every candidate scored for a digest, included or not.

    This is the training set for the shortlisting classifier: features (item text + user prefs
    at prefs_version) → score from the LLM, plus feedback labels joined on (user, item).
    """

    __tablename__ = "digest_items"

    digest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("digests.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    score: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text, default="")
    included: Mapped[bool] = mapped_column(Boolean, default=False)
    rank: Mapped[int | None] = mapped_column(Integer)
    blurb: Mapped[str | None] = mapped_column(Text)  # the rewritten line that went in the email

    digest: Mapped[Digest] = relationship(back_populates="candidates")
    item: Mapped[Item] = relationship(lazy="joined")


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    digest_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("digests.id", ondelete="SET NULL")
    )
    signal: Mapped[FeedbackSignal] = mapped_column(Enum(FeedbackSignal, native_enum=False))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
