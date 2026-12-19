"""Search stage.

Two kinds of search feed each digest:
- Area searches: shared by every user with the same area_key, run at most once per window.
- Personal searches: a stored list of queries + sites per user, planned from their preferences
  and only re-planned when preferences change (prefs_version), to save tokens.
"""

import asyncio
import logging
from datetime import date

from langfuse import observe
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import AreaSearchRun, Item, SavedSearch, Scope, SearchKind, User
from app.observability import anthropic_client
from app.pipeline.research import research
from app.pipeline.schemas import FoundItem, SearchPlan
from app.topics import TOPIC_LABELS

log = logging.getLogger(__name__)

# Area research is split into themed passes so one call doesn't spend its whole search budget
# on whatever is loudest that week.
AREA_THEMES: list[tuple[str, str]] = [
    (
        "civic",
        "local government and civic life: city council / county commission decisions, new "
        "ordinances, budgets, zoning and development approvals, transit and street changes, "
        "school board decisions, public comment periods opening",
    ),
    (
        "openings",
        "places opening, closing or changing: restaurants, bars, cafes, shops, venues, parks, "
        "trails, libraries, community spaces",
    ),
    (
        "community",
        "other things residents should know: health or environmental advisories, new programs "
        "for families or seniors, volunteer calls, notable local business or arts news",
    ),
]


def describe_area(user: User) -> str:
    """The place an area search looks at: the whole city or county behind the user's area key.

    Area search results are shared by every user with the same area key, so this must only use
    what the area key itself names. It must not include the user's neighborhood or ZIP code, and
    for a city it must not include the county either: some cities span several counties (New
    York City spans five), and the area key doesn't distinguish between them.
    """
    if user.scope == Scope.county and user.county:
        return f"{user.county}, {user.state}"
    return f"{user.city}, {user.state}"


def describe_user_location(user: User) -> str:
    """The place a personal search or planning prompt looks at. Includes the neighborhood and
    ZIP code for users who chose the neighborhood scope, since these results are not shared."""
    parts = [user.area_label]
    if user.scope == Scope.neighborhood and user.zip:
        parts.append(f"(ZIP {user.zip}; prioritize news near this neighborhood)")
    if user.county and user.scope != Scope.county:
        parts.append(f"in {user.county}")
    return " ".join(parts)


def _to_rows(
    items: list[FoundItem], *, area_key: str, window_end: date, user_id, found_by: str
) -> list[dict]:
    return [
        {
            "area_key": area_key,
            "window_end": window_end,
            "user_id": user_id,
            "title": i.title,
            "summary": i.summary,
            "why_it_matters": i.why_it_matters,
            "url": i.url,
            "source": i.source,
            "category": i.category,
            "published": i.published,
            "found_by": found_by,
        }
        for i in items
    ]


async def _save(session: AsyncSession, rows: list[dict]) -> None:
    if rows:
        await session.execute(pg_insert(Item).values(rows).on_conflict_do_nothing())


@observe(name="area-search")
async def ensure_area_items(
    session: AsyncSession, user: User, window_start: date, window_end: date
) -> None:
    area_key = user.area_key
    assert area_key
    done = await session.get(AreaSearchRun, (area_key, window_end))
    if done:
        log.info("area search cache hit: %s %s", area_key, window_end)
        return

    where = describe_area(user)

    async def one(theme: str, desc: str) -> list[dict]:
        found = await research(
            task=f"Find what's new in {where} this week. Focus on {desc}.",
            window_start=window_start,
            window_end=window_end,
        )
        return _to_rows(
            found, area_key=area_key, window_end=window_end, user_id=None, found_by=f"area:{theme}"
        )

    batches = await asyncio.gather(*(one(t, d) for t, d in AREA_THEMES))
    await _save(session, [r for b in batches for r in b])
    await session.execute(
        pg_insert(AreaSearchRun)
        .values(area_key=area_key, window_end=window_end)
        .on_conflict_do_nothing()
    )
    await session.commit()


PLAN_PROMPT = """\
Plan the personal searches for one subscriber of a weekly local-news digest.

Area: {where}
Topics they picked: {topics}
In their own words, what they care about: {interests}
What they want to skip: {avoid}

Everyone in the area already gets broad searches for civic news, openings/closings, and community
news. Your job is the long tail specific to this person. Propose 3-6 searches:
- "query": a web search query that would surface *new* things this week (include the place name).
- "site": a specific local website worth checking weekly for this person's interests (a
  neighborhood association, a niche local blog, a parks department page). Bare domain only, and
  only domains you're confident exist.
Don't duplicate the broad area searches. Return fewer searches if their interests are narrow."""


@observe(name="plan-searches")
async def ensure_saved_searches(session: AsyncSession, user: User) -> list[SavedSearch]:
    current = [s for s in user.saved_searches if s.prefs_version == user.prefs_version]
    if current:
        return current

    s = get_settings()
    topics = ", ".join(TOPIC_LABELS.get(t, t) for t in user.topics) or "(none picked)"
    response = await anthropic_client().messages.parse(
        model=s.research_model,
        max_tokens=4000,
        output_format=SearchPlan,
        output_config={"effort": "low"},
        messages=[
            {
                "role": "user",
                "content": PLAN_PROMPT.format(
                    where=describe_user_location(user),
                    topics=topics,
                    interests=user.interests or "(nothing written)",
                    avoid=user.avoid or "(nothing)",
                ),
            }
        ],
    )
    plan = response.parsed_output.searches if response.parsed_output else []
    await session.execute(delete(SavedSearch).where(SavedSearch.user_id == user.id))
    rows = [
        SavedSearch(
            user_id=user.id,
            kind=SearchKind(p.kind),
            value=p.value.strip(),
            rationale=p.rationale,
            prefs_version=user.prefs_version,
        )
        for p in plan[:6]
    ]
    session.add_all(rows)
    await session.commit()
    await session.refresh(user, ["saved_searches"])
    return rows


@observe(name="personal-search")
async def run_personal_searches(
    session: AsyncSession, user: User, window_start: date, window_end: date
) -> None:
    searches = await ensure_saved_searches(session, user)
    if not searches:
        return
    area_key = user.area_key
    assert area_key
    # Personal results are also cached per window, so repeated "run now" clicks within a day
    # don't re-search unless preferences changed (which clears saved searches above).
    existing = await session.scalar(
        select(Item.id)
        .where(
            Item.user_id == user.id,
            Item.window_end == window_end,
            Item.found_by.like(f"user:v{user.prefs_version}:%"),
        )
        .limit(1)
    )
    if existing:
        return

    queries = [s.value for s in searches if s.kind == SearchKind.query]
    sites = [s.value for s in searches if s.kind == SearchKind.site]
    where = describe_user_location(user)
    tag = f"user:v{user.prefs_version}"

    async def run_queries() -> list[dict]:
        if not queries:
            return []
        bullet = "\n".join(f"- {q}" for q in queries)
        found = await research(
            task=(
                f"Run these searches for a resident of {where} and report what's new this week. "
                f"Their interests: {user.interests or ', '.join(user.topics)}.\n{bullet}"
            ),
            window_start=window_start,
            window_end=window_end,
        )
        return _to_rows(
            found,
            area_key=area_key,
            window_end=window_end,
            user_id=user.id,
            found_by=f"{tag}:queries",
        )

    async def run_sites() -> list[dict]:
        if not sites:
            return []
        found = await research(
            task=f"Check these sites for anything new this week relevant to {where}.",
            window_start=window_start,
            window_end=window_end,
            allowed_domains=sites,
            max_uses=max(2, len(sites) * 2),
        )
        return _to_rows(
            found,
            area_key=area_key,
            window_end=window_end,
            user_id=user.id,
            found_by=f"{tag}:sites",
        )

    a, b = await asyncio.gather(run_queries(), run_sites())
    await _save(session, a + b)
    await session.commit()
