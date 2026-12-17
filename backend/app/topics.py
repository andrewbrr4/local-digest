"""Topic catalogue shown in the preferences UI. Keys are stable; labels/hints can change."""

from typing import TypedDict


class Topic(TypedDict):
    key: str
    label: str
    hint: str


TOPICS: list[Topic] = [
    {"key": "food", "label": "Restaurants & food", "hint": "openings, closings, new menus"},
    {"key": "civic", "label": "Local government", "hint": "ordinances, council votes, budgets"},
    {"key": "development", "label": "Housing & development", "hint": "zoning, new buildings"},
    {"key": "schools", "label": "Schools", "hint": "district decisions, closures, boundaries"},
    {
        "key": "transit",
        "label": "Transit & streets",
        "hint": "service changes, roadwork, bike lanes",
    },
    {"key": "outdoors", "label": "Parks & outdoors", "hint": "trail openings, park projects"},
    {"key": "arts", "label": "Arts & culture", "hint": "new venues, exhibits, festivals announced"},
    {"key": "business", "label": "Local business", "hint": "shops opening, closing, moving"},
    {"key": "safety", "label": "Public safety", "hint": "policy changes, not crime blotter"},
    {"key": "health", "label": "Health & environment", "hint": "air quality, clinics, advisories"},
    {"key": "volunteer", "label": "Ways to get involved", "hint": "public comment, volunteering"},
    {"key": "family", "label": "Kids & family", "hint": "programs, camps, libraries"},
]

TOPIC_KEYS = {t["key"] for t in TOPICS}
TOPIC_LABELS = {t["key"]: t["label"] for t in TOPICS}
