"""Write the email copy: subject, intro, and one blurb per shortlisted item."""

import json

from langfuse import observe

from app.config import get_settings
from app.models import User
from app.observability import anthropic_client
from app.pipeline.schemas import Composed
from app.pipeline.shortlist import Scored

COMPOSE_PROMPT = """\
Write this week's local digest email for a resident of {where}.

What they care about: {interests}

Items, in the order they'll appear:
{items}

Write:
- subject: specific and inviting, mention one or two concrete things (not "Your weekly digest").
- intro: 2-3 warm, plain sentences. Name what stands out. End with a light nudge to get out and
  see something or have a say (a comment period, a new place to try), when there is one.
- blurbs: one per item, in the same order, 25-45 words each. Lead with the news, then why it
  matters to them. Facts only from the item; don't invent details, prices, or quotes.

Tone: a well-informed neighbor, not a marketer. No emojis, no exclamation marks."""


@observe(name="compose")
async def compose(user: User, picks: list[Scored]) -> Composed:
    s = get_settings()
    items = "\n".join(
        json.dumps(
            {
                "title": p.item.title,
                "summary": p.item.summary,
                "why_it_matters": p.item.why_it_matters,
                "source": p.item.source,
            }
        )
        for p in picks
    )
    resp = await anthropic_client().messages.parse(
        model=s.research_model,
        max_tokens=8000,
        output_format=Composed,
        output_config={"effort": "low"},
        messages=[
            {
                "role": "user",
                "content": COMPOSE_PROMPT.format(
                    where=user.area_label,
                    interests=user.interests or ", ".join(user.topics) or "general local news",
                    items=items,
                ),
            }
        ],
    )
    out = resp.parsed_output
    if out is None:
        raise RuntimeError(f"compose returned no output (stop_reason={resp.stop_reason})")
    # Pad/trim defensively so blurbs always line up with items.
    blurbs = (out.blurbs + [p.item.summary for p in picks])[: len(picks)]
    for i, p in enumerate(picks):
        if not blurbs[i].strip():
            blurbs[i] = p.item.summary
    out.blurbs = blurbs
    return out
