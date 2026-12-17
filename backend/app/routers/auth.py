"""Passwordless sign-in: email a magic link, exchange it for a session cookie."""

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy import select

from app.config import get_settings
from app.deps import SESSION_COOKIE, CurrentUser, Session
from app.email.render import render_magic_link
from app.email.send import send_email
from app.models import User
from app.tokens import sign, unsign

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignInRequest(BaseModel):
    email: EmailStr


class SignInResponse(BaseModel):
    sent: bool
    dev_link: str | None = None  # only in dev, so you can sign in without an inbox


@router.post("/request")
async def request_link(body: SignInRequest, session: Session) -> SignInResponse:
    s = get_settings()
    email = body.email.lower()
    user = await session.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email)
        session.add(user)
        await session.commit()
    token = sign("magic", {"u": str(user.id)})
    link = f"{s.app_url}/api/auth/verify?token={token}"
    await send_email(to=email, subject="Sign in to Local Digest", html=render_magic_link(link))
    return SignInResponse(sent=True, dev_link=None if s.is_prod else link)


def _set_session(response: Response, user_id: str) -> None:
    s = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        sign("session", {"u": user_id}),
        max_age=s.session_max_age_days * 86400,
        httponly=True,
        secure=s.is_prod,
        samesite="lax",
    )


@router.get("/verify", include_in_schema=False)
async def verify(token: str) -> RedirectResponse:
    s = get_settings()
    payload = unsign("magic", token, s.magic_link_max_age_minutes * 60)
    if not payload:
        raise HTTPException(400, "This sign-in link is invalid or expired. Request a new one.")
    resp = RedirectResponse(f"{s.app_url}/settings", status_code=303)
    _set_session(resp, payload["u"])
    return resp


@router.post("/logout")
async def logout(response: Response) -> dict:
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


class Me(BaseModel):
    id: str
    email: str


@router.get("/me")
async def me(user: CurrentUser) -> Me:
    return Me(id=str(user.id), email=user.email)
