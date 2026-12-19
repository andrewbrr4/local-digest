"""Links inside emails: record clicks and more/less-like-this, then redirect."""

import uuid
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse

from app.config import get_settings
from app.deps import Session
from app.models import Feedback, FeedbackSignal, Item
from app.tokens import unsign

router = APIRouter(prefix="/api/t", include_in_schema=False)


def thanks_page_url(signal: str, story_title: str) -> str:
    """The web app's thank-you page, with the title escaped so characters like & and # survive."""
    query = urlencode({"signal": signal, "title": story_title[:120]})
    return f"{get_settings().app_url}/thanks?{query}"


@router.get("/{kind}/{token}")
async def track(kind: str, token: str, session: Session) -> RedirectResponse:
    if kind not in ("click", "up", "down"):
        raise HTTPException(404)
    payload = unsign("track", token)
    if not payload:
        raise HTTPException(400, "Invalid link")
    item = await session.get(Item, uuid.UUID(payload["i"]))
    if not item:
        raise HTTPException(404)
    session.add(
        Feedback(
            user_id=uuid.UUID(payload["u"]),
            item_id=item.id,
            digest_id=uuid.UUID(payload["d"]),
            signal=FeedbackSignal(kind),
        )
    )
    await session.commit()
    if kind == "click":
        return RedirectResponse(item.url, status_code=302)
    return RedirectResponse(thanks_page_url(kind, item.title), status_code=302)
