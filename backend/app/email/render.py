"""Render emails from Jinja templates. Tracking/feedback links are signed tokens."""

from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import get_settings
from app.models import User
from app.pipeline.schemas import Composed
from app.pipeline.shortlist import Scored
from app.tokens import sign

env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)


def _link(kind: str, user: User, digest_id, item_id) -> str:
    token = sign("track", {"u": str(user.id), "d": str(digest_id), "i": str(item_id)})
    return f"{get_settings().app_url}/api/t/{kind}/{token}"


def render_digest(
    *, user: User, digest_id, composed: Composed, picks: list[Scored], window_end: date
) -> str:
    s = get_settings()
    items = [
        {
            "title": p.item.title,
            "blurb": blurb,
            "source": p.item.source,
            "category": p.item.category,
            "read_url": _link("click", user, digest_id, p.item.id),
            "up_url": _link("up", user, digest_id, p.item.id),
            "down_url": _link("down", user, digest_id, p.item.id),
        }
        for p, blurb in zip(picks, composed.blurbs, strict=True)
    ]
    return env.get_template("digest.html").render(
        area=user.area_label,
        date=window_end.strftime("%B %-d, %Y"),
        intro=composed.intro,
        items=items,
        prefs_url=f"{s.app_url}/settings",
    )


def render_magic_link(link: str) -> str:
    return env.get_template("magic_link.html").render(link=link)


def render_empty(*, user: User, window_end: date) -> str:
    return env.get_template("empty.html").render(
        area=user.area_label,
        date=window_end.strftime("%B %-d, %Y"),
        prefs_url=f"{get_settings().app_url}/settings",
    )
