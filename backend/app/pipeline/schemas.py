"""Structured-output shapes for every LLM call in the pipeline.

Kept flat on purpose (lesson from MyReps: nested list-of-object schemas occasionally come back
as JSON-encoded strings; flat lists of primitives / shallow objects are reliable).
"""

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "food",
    "civic",
    "development",
    "schools",
    "transit",
    "outdoors",
    "arts",
    "business",
    "safety",
    "health",
    "volunteer",
    "family",
    "other",
]


class FoundItem(BaseModel):
    title: str = Field(description="Short headline, e.g. 'Taqueria Lupita opens on Main St'")
    summary: str = Field(description="2-3 factual sentences: what, where, when.")
    why_it_matters: str = Field(description="One sentence on why a resident would care.")
    url: str = Field(description="URL of the source page, copied exactly from a search result.")
    source: str = Field(description="Publication or site name.")
    category: Category
    published: str | None = Field(description="Publication date as YYYY-MM-DD if known.")


class Findings(BaseModel):
    items: list[FoundItem]


class PlannedSearch(BaseModel):
    kind: Literal["query", "site"]
    value: str = Field(
        description="For 'query': a web search query. For 'site': a bare domain like example.org."
    )
    rationale: str


class SearchPlan(BaseModel):
    searches: list[PlannedSearch]


class ScoredItem(BaseModel):
    index: int
    score: int = Field(ge=0, le=10)
    reason: str = Field(description="Under 15 words.")


class Scores(BaseModel):
    scores: list[ScoredItem]


class Composed(BaseModel):
    subject: str = Field(description="Email subject line, under 70 characters.")
    intro: str = Field(description="2-3 sentence friendly opener summarizing the week.")
    blurbs: list[str] = Field(
        description="One blurb per item, in the same order as the items given. 25-45 words each."
    )
