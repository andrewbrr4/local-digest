"""Fast unit tests: no database, no network, no LLM calls."""

from datetime import date
from types import SimpleNamespace

import pytest

from app.models import FeedbackSignal, Scope, User
from app.pipeline import research
from app.pipeline.run import current_window
from app.pipeline.shortlist import CATEGORY_PRIOR_WEIGHT, category_priors
from app.tokens import sign, unsign


def test_norm_ignores_scheme_www_and_trailing_slash():
    assert research._norm("https://www.Example.com/a/b/") == research._norm(
        "http://example.com/a/b"
    )
    assert research._norm("https://example.com/a") != research._norm("https://example.com/b")


def test_result_urls_collects_search_results_and_skips_errors():
    msg = SimpleNamespace(
        content=[
            SimpleNamespace(type="text"),
            SimpleNamespace(
                type="web_search_tool_result",
                content=[SimpleNamespace(url="https://news.example.com/story/")],
            ),
            # Server-tool errors come back as an object, not a list.
            SimpleNamespace(type="web_search_tool_result", content=SimpleNamespace(error_code="x")),
            SimpleNamespace(
                type="web_fetch_tool_result", content=SimpleNamespace(url="https://city.gov/notice")
            ),
        ]
    )
    assert research._result_urls(msg) == {"news.example.com/story", "city.gov/notice"}


def test_category_priors_no_feedback_is_neutral():
    assert category_priors([]) == {}


def test_category_priors_direction_and_bounds():
    p = category_priors([(FeedbackSignal.up, "food")] * 20 + [(FeedbackSignal.down, "safety")] * 20)
    assert 0 < p["food"] < CATEGORY_PRIOR_WEIGHT
    assert -CATEGORY_PRIOR_WEIGHT < p["safety"] < 0
    assert p["food"] == pytest.approx(-p["safety"])


def test_category_priors_click_is_weaker_than_up():
    up = category_priors([(FeedbackSignal.up, "arts")])["arts"]
    click = category_priors([(FeedbackSignal.click, "arts")])["arts"]
    assert 0 < click < up


def test_current_window_is_fixed_length():
    start, end = current_window(date(2026, 12, 16))
    assert (end - start).days == 7
    assert end == date(2026, 12, 16)


def test_area_key_by_scope():
    u = User(email="a@b.c", city="Asheville", county="Buncombe County", state="NC")
    u.scope = Scope.city
    assert u.area_key == "nc:city:asheville"
    u.scope = Scope.county
    assert u.area_key == "nc:county:buncombe county"
    u.scope = Scope.neighborhood  # neighborhoods share the city-wide area search
    assert u.area_key == "nc:city:asheville"
    assert User(email="x@y.z").area_key is None


def test_tokens_round_trip_and_salt_isolation():
    t = sign("magic", {"u": "123"})
    assert unsign("magic", t) == {"u": "123"}
    assert unsign("session", t) is None  # a magic link can't be used as a session cookie
    assert unsign("magic", t + "x") is None
