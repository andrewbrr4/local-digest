"""One research call: Claude + server-side web search → validated Findings.

Claude runs the searches itself (web_search_20260318, with dynamic filtering) and answers with
structured output in the same request. Afterwards we drop any item whose URL wasn't actually
returned by a search: models sometimes produce plausible-looking URLs from memory, and a
local digest that links to dead pages loses trust fast.
"""

import logging
from datetime import date
from urllib.parse import urlsplit

from anthropic.types import ParsedMessage

from app.config import get_settings
from app.observability import anthropic_client
from app.pipeline.schemas import Findings, FoundItem

log = logging.getLogger(__name__)

MAX_RESUMES = 4


def _norm(url: str) -> str:
    p = urlsplit(url.strip())
    return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/')}"


def _result_urls(message: ParsedMessage) -> set[str]:
    urls: set[str] = set()
    for block in message.content:
        if block.type == "web_search_tool_result" and isinstance(block.content, list):
            urls.update(_norm(r.url) for r in block.content if getattr(r, "url", None))
        elif block.type == "web_fetch_tool_result":
            url = getattr(getattr(block, "content", None), "url", None)
            if url:
                urls.add(_norm(url))
    return urls


RESEARCH_SYSTEM = """\
You research hyperlocal news for a weekly email digest. Today is {today}.

You're looking for things that are newly relevant to residents of a specific place: a restaurant
opening, an ordinance passed, a rezoning approved, a bus route changing, a school boundary vote,
a park reopening. Not an events calendar: skip one-off events (concerts, markets, games) unless
something new was announced (a new venue, a festival's first year, a recurring program launching).

Rules:
- Only include things published or decided between {start} and {end}. Older context is fine to
  mention in a summary but the news itself must be from that window.
- Only include items you found in search results, and copy each item's URL exactly from the
  result. Never construct or guess a URL.
- Prefer primary and local sources: city/county sites, local newspapers, local TV, neighborhood
  blogs, restaurant news sites. Skip national roundups that barely mention the place.
- Stay inside the area. A neighboring town counts only if residents would plausibly care
  (e.g. a major opening just over the line).
- Write plainly. No hype, no emojis.
- It is fine to return few or zero items if the week was quiet. Never pad.
"""


async def research(
    *,
    task: str,
    window_start: date,
    window_end: date,
    allowed_domains: list[str] | None = None,
    max_uses: int | None = None,
) -> list[FoundItem]:
    s = get_settings()
    client = anthropic_client()
    tool: dict = {
        "type": "web_search_20260318",
        "name": "web_search",
        "max_uses": max_uses or s.web_search_max_uses,
    }
    if allowed_domains:
        tool["allowed_domains"] = allowed_domains

    system = RESEARCH_SYSTEM.format(
        today=window_end.isoformat(), start=window_start.isoformat(), end=window_end.isoformat()
    )
    messages: list = [{"role": "user", "content": task}]
    pool: set[str] = set()
    response: ParsedMessage[Findings] | None = None

    for _ in range(MAX_RESUMES + 1):
        response = await client.messages.parse(
            model=s.research_model,
            max_tokens=16000,
            system=system,
            messages=messages,
            tools=[tool],
            output_format=Findings,
            output_config={"effort": s.research_effort},
        )
        pool |= _result_urls(response)
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})

    assert response is not None
    if response.stop_reason == "refusal":
        log.warning("research refused: %s", response.stop_details)
        return []
    findings = response.parsed_output
    if findings is None:
        log.warning("research returned no parsable output (stop_reason=%s)", response.stop_reason)
        return []

    kept = [i for i in findings.items if _norm(i.url) in pool]
    dropped = len(findings.items) - len(kept)
    if dropped:
        log.info("dropped %d item(s) with URLs not in search results", dropped)
    return kept
