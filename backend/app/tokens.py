"""Signed, stateless tokens for magic links, sessions, and email tracking links."""

from typing import Any

from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import get_settings


def _serializer(salt: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret.get_secret_value(), salt=salt)


def sign(salt: str, payload: Any) -> str:
    return _serializer(salt).dumps(payload)


def unsign(salt: str, token: str, max_age_seconds: int | None = None) -> Any | None:
    try:
        return _serializer(salt).loads(token, max_age=max_age_seconds)
    except BadSignature:
        return None
