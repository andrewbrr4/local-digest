"""Fast unit tests: no database, no network, no LLM calls."""

from datetime import date
from types import SimpleNamespace

import pytest

from app.models import FeedbackSignal, Scope, User
from app.pipeline import research
from app.pipeline.run import current_window
from app.pipeline.search import describe_area, describe_user_location
from app.pipeline.shortlist import CATEGORY_PRIOR_WEIGHT, category_priors
from app.routers.tracking import thanks_page_url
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


def test_shared_area_search_does_not_include_one_users_neighborhood():
    """Area search results are shared by everyone with the same area key, so the place we
    search for must describe the whole area, never the neighborhood of whichever user ran first.
    """
    neighborhood_user = User(
        email="a@b.c",
        neighborhood="West End",
        city="Asheville",
        county="Buncombe County",
        state="NC",
        zip="28806",
        scope=Scope.neighborhood,
    )
    city_user = User(
        email="d@e.f", city="Asheville", county="Buncombe County", state="NC", scope=Scope.city
    )
    assert describe_area(neighborhood_user) == describe_area(city_user)
    assert "28806" not in describe_area(neighborhood_user)
    assert "West End" not in describe_area(neighborhood_user)

    # Personal searches are not shared, so they keep the neighborhood detail.
    assert "28806" in describe_user_location(neighborhood_user)


def test_shared_area_search_for_county_scope_names_the_county():
    county_user = User(
        email="a@b.c", city="Asheville", county="Buncombe County", state="NC", scope=Scope.county
    )
    assert describe_area(county_user) == "Buncombe County, NC"


def test_thanks_redirect_escapes_story_title():
    url = thanks_page_url("up", "Bars & cafes #1 on Main St")
    assert "title=Bars+%26+cafes+%231+on+Main+St" in url


def test_shared_city_search_does_not_include_one_users_county():
    """A city can span several counties (New York City spans five), and the area key only names
    the city, so the county of whichever user ran first must not narrow everyone's search."""
    brooklyn_user = User(email="a@b.c", city="New York", county="Kings County", state="NY")
    queens_user = User(email="d@e.f", city="New York", county="Queens County", state="NY")
    brooklyn_user.scope = queens_user.scope = Scope.city
    assert describe_area(brooklyn_user) == describe_area(queens_user) == "New York, NY"
