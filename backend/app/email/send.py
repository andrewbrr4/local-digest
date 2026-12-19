"""Email delivery: Resend in prod, a local outbox folder in dev."""

import logging
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)
OUTBOX = Path(__file__).resolve().parents[2] / ".outbox"


async def send_email(*, to: str, subject: str, html: str) -> None:
    s = get_settings()
    if not s.resend_api_key:
        OUTBOX.mkdir(exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", subject.lower())[:50]
        path = OUTBOX / f"{datetime.now(UTC):%Y%m%dT%H%M%S}-{slug}.html"
        path.write_text(html)
        log.info("email to %s (not sent, no RESEND_API_KEY): %s → %s", to, subject, path)
        return
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {s.resend_api_key.get_secret_value()}"},
            json={"from": s.email_from, "to": [to], "subject": subject, "html": html},
        )
        if resp.is_error:
            # Resend explains rejections (unverified domain, testing-mode recipient) in the body.
            # Log it server-side only: exception messages end up in digests.error, which the API
            # returns to users.
            log.error("Resend rejected email (%s): %s", resp.status_code, resp.text)
            raise RuntimeError(f"Email delivery failed ({resp.status_code})")
