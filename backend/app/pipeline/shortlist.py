"""Shortlisting: narrow the candidate pool to what goes in the email.

v1 is a hybrid of two signals:
1. LLM relevance score (0-10) from a lightweight model, given the user's preferences and their
   recent thumbs-up/down examples (in-context learning from feedback).
2. A per-user category prior learned from feedback (Laplace-smoothed up/down ratio per
   category), added as a small boost/penalty.

Every candidate and its scores are stored in digest_items, so a trained classifier
(cross-encoder, etc.) can later replace or blend with signal 1 without changing the pipeline.
"""

import json
import logging
import uuid
from collections import Counter
from dataclasses import dataclass

from langfuse import observe
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Digest, DigestItem, Feedback, FeedbackSignal, Item, User
from app.observability import anthropic_client
from app.pipeline.schemas import Scores
from app.topics import TOPIC_LABELS

log = logging.getLogger(__name__)

CATEGORY_PRIOR_WEIGHT = 1.5  # max points the category prior can add or remove
BATCH = 40


@dataclass
class Scored:
    item: Item
    llm_score: float
    prior: float
    reason: str

    @property
    def final(self) -> float:
        return self.llm_score + self.prior


def _key(url: str) -> str:
    return url.strip().rstrip("/").lower()


async def candidates(session: AsyncSession, user: User, window_end) -> list[Item]:
    """Area items + this user's personal items for the window, minus anything already sent."""
    rows = (
        await session.scalars(
            select(Item).where(
                Item.area_key == user.area_key,
                Item.window_end == window_end,
                (Item.user_id.is_(None)) | (Item.user_id == user.id),
            )
        )
    ).all()
    sent_urls = await session.scalars(
        select(Item.url)
        .join(DigestItem, DigestItem.item_id == Item.id)
        .join(Digest, Digest.id == DigestItem.digest_id)
        .where(DigestItem.included, Digest.user_id == user.id, Digest.emailed)
    )
    already_sent = {_key(u) for u in sent_urls}
    seen: set[str] = set()
    out: list[Item] = []
    for it in rows:
        key = _key(it.url)
        if key in seen or key in already_sent:
            continue
        seen.add(key)
        out.append(it)
    return out


def category_priors(signals: list[tuple[FeedbackSignal, str]]) -> dict[str, float]:
    """Per-category score adjustment in [-CATEGORY_PRIOR_WEIGHT, +CATEGORY_PRIOR_WEIGHT].

    Laplace-smoothed share of positive feedback, centered on zero: no feedback → no effect,
    one thumbs-down → a mild penalty, consistent thumbs-down → approaches the full penalty.
    Clicks count as half a thumbs-up.
    """
    ups: Counter[str] = Counter()
    downs: Counter[str] = Counter()
    for signal, cat in signals:
        if signal == FeedbackSignal.down:
            downs[cat] += 1
        else:
            ups[cat] += 1 if signal == FeedbackSignal.up else 0.5
    priors = {}
    for cat in set(ups) | set(downs):
        ratio = (ups[cat] + 1) / (ups[cat] + downs[cat] + 2)
        priors[cat] = (ratio - 0.5) * 2 * CATEGORY_PRIOR_WEIGHT
    return priors


async def feedback_context(session: AsyncSession, user_id: uuid.UUID):
    rows = (
        await session.execute(
            select(Feedback.signal, Item.title, Item.category)
            .join(Item, Item.id == Feedback.item_id)
            .where(Feedback.user_id == user_id)
            .order_by(Feedback.created_at.desc())
            .limit(200)
        )
    ).all()
    liked = list(dict.fromkeys(t for s, t, _ in rows if s != FeedbackSignal.down))[:10]
    disliked = list(dict.fromkeys(t for s, t, _ in rows if s == FeedbackSignal.down))[:10]
    priors = category_priors([(s, c) for s, _, c in rows])
    return liked, disliked, priors


SCORE_PROMPT = """\
Score how much this person would want each item in their weekly local digest.

About them:
- Lives in: {where}
- Topics they picked: {topics}
- In their words: {interests}
- Wants to skip: {avoid}
{examples}
Scoring guide: 9-10 they'd be upset to miss it; 6-8 clearly relevant; 3-5 generally useful local
news; 0-2 irrelevant, outside their area, stale, or something they asked to skip. Civic items
that affect everyone nearby (a new ordinance, a tax change, a closure) deserve at least a 5 even
without a matching topic: part of the point is keeping busy people informed.

Items:
{items}

Return one score per item, using the item's index."""


@observe(name="shortlist")
async def shortlist(
    session: AsyncSession, user: User, window_end
) -> tuple[list[Scored], list[Scored]]:
    """Returns (included, all_scored)."""
    s = get_settings()
    pool = await candidates(session, user, window_end)
    if not pool:
        return [], []
    liked, disliked, priors = await feedback_context(session, user.id)

    examples = ""
    if liked:
        examples += "- Recently liked: " + "; ".join(liked) + "\n"
    if disliked:
        examples += "- Recently marked not interested: " + "; ".join(disliked) + "\n"

    scored: list[Scored] = []
    for start in range(0, len(pool), BATCH):
        chunk = pool[start : start + BATCH]
        listing = "\n".join(
            json.dumps(
                {"index": i, "title": it.title, "category": it.category, "summary": it.summary}
            )
            for i, it in enumerate(chunk)
        )
        resp = await anthropic_client().messages.parse(
            model=s.shortlist_model,
            max_tokens=8000,
            output_format=Scores,
            output_config={"effort": "low"},
            messages=[
                {
                    "role": "user",
                    "content": SCORE_PROMPT.format(
                        where=user.area_label,
                        topics=", ".join(TOPIC_LABELS.get(t, t) for t in user.topics) or "none",
                        interests=user.interests or "(not given)",
                        avoid=user.avoid or "(nothing)",
                        examples=examples,
                        items=listing,
                    ),
                }
            ],
        )
        by_index = {x.index: x for x in (resp.parsed_output.scores if resp.parsed_output else [])}
        for i, it in enumerate(chunk):
            x = by_index.get(i)
            scored.append(
                Scored(
                    item=it,
                    llm_score=float(x.score) if x else 0.0,
                    prior=priors.get(it.category, 0.0),
                    reason=x.reason if x else "unscored",
                )
            )

    scored.sort(key=lambda x: x.final, reverse=True)
    included = [x for x in scored if x.final >= s.shortlist_min_score][: s.digest_max_items]
    return included, scored
