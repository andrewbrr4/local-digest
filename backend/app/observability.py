"""Langfuse + Anthropic wiring.

Langfuse v5 is OpenTelemetry-native: creating the client registers the global tracer provider.
The Anthropic SDK (2.x) emits gen_ai.* OTel spans on that global provider, which Langfuse picks
up as generations (model, tokens, cost, and — with content_mode="content" — prompts/outputs).
So pipeline stages are wrapped in @observe, and every Claude call inside them nests automatically.

Order matters: init_tracing() must run before the first Anthropic client is created.
"""

import logging
from functools import lru_cache

from anthropic import AsyncAnthropic
from langfuse import Langfuse, get_client

from app.config import get_settings

log = logging.getLogger(__name__)
_langfuse: Langfuse | None = None


def init_tracing() -> None:
    global _langfuse
    s = get_settings()
    logging.getLogger("langfuse").setLevel(logging.ERROR)  # it's chatty, even when disabled
    if not (s.langfuse_public_key and s.langfuse_secret_key):
        log.warning("Langfuse keys not set; tracing disabled")
        return
    _langfuse = Langfuse(
        public_key=s.langfuse_public_key,
        secret_key=s.langfuse_secret_key.get_secret_value(),
        base_url=s.langfuse_base_url,
        environment=s.environment,
    )


def flush_tracing() -> None:
    if _langfuse:
        _langfuse.flush()


def current_trace_id() -> str | None:
    if not _langfuse:
        return None
    return get_client().get_current_trace_id()


@lru_cache
def anthropic_client() -> AsyncAnthropic:
    s = get_settings()
    return AsyncAnthropic(
        api_key=s.anthropic_api_key.get_secret_value() if s.anthropic_api_key else None,
        open_telemetry={"traces": {"content_mode": "content"}},
        max_retries=3,
    )
