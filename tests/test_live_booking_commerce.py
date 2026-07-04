import os
import json
from pathlib import Path

import pytest
from dotenv import load_dotenv

from tourist_companion_ai.commerce_schemas import (
    HotelSearchRequest,
    RestaurantSearchRequest,
)
from tourist_companion_ai.cli import main
from tourist_companion_ai.tools.commerce_clients import (
    ingest_pinecone_policy,
    query_pinecone_policies,
    search_hotel_offers,
    search_restaurants,
)
from tourist_companion_ai.tools.official_site_scraper import fetch_permitted_html

load_dotenv()

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("RUN_LIVE_TESTS") != "1",
        reason="set RUN_LIVE_TESTS=1 to execute real commerce provider calls",
    ),
]


def _require(*names: str) -> None:
    missing = [name for name in names if not os.getenv(name, "").strip()]
    if missing:
        pytest.skip(f"missing live provider configuration: {', '.join(missing)}")


def test_live_geoapify_hotel_search() -> None:
    _require("GEOAPIFY_API_KEY")
    request = HotelSearchRequest.model_validate_json(
        (Path(__file__).parents[1] / "examples" / "hotel_search.json").read_text()
    )
    offers = search_hotel_offers(request)
    assert offers, "expected at least one hotel offer for the Ella example"
    assert all(offer.evidence.provider == "geoapify_estimated" for offer in offers)
    assert all(offer.currency for offer in offers)


def test_live_geoapify_restaurant_search() -> None:
    _require("GEOAPIFY_API_KEY")
    request = RestaurantSearchRequest.model_validate_json(
        (Path(__file__).parents[1] / "examples" / "restaurant_search.json").read_text()
    )
    restaurants = search_restaurants(request)
    assert restaurants
    assert all(option.evidence.provider == "geoapify" for option in restaurants)


def test_live_pinecone_policy_query() -> None:
    _require("PINECONE_API_KEY", "PINECONE_INDEX_HOST", "PINECONE_NAMESPACE")
    policy_path = Path(__file__).parents[1] / "data" / "policies" / "triploop_commerce_policy.md"
    ingest_pinecone_policy(
        policy_path.read_text(encoding="utf-8"),
        record_id="triploop-commerce-proposal-policy",
        provider="triploop",
        hotel_id="triploop-general",
        policy_type="booking_approval",
        source_url=(
            "https://github.com/Agentrix-ComES/AGENTRIX26-TEAM26-TheByteForce/"
            "blob/main/data/policies/triploop_commerce_policy.md"
        ),
    )
    policies = query_pinecone_policies(
        "What approval is required before a booking?",
        hotel_id="triploop-general",
        provider="triploop",
    )
    assert isinstance(policies, list)


def test_live_approved_official_site() -> None:
    _require("SCRAPER_USER_AGENT", "SCRAPER_TEST_URL")
    html, final_url = fetch_permitted_html(os.environ["SCRAPER_TEST_URL"])
    assert html
    assert final_url.startswith("https://")


@pytest.mark.parametrize("example_name", ["hotel_search.json", "restaurant_search.json"])
def test_live_commerce_cli(example_name: str, capsys) -> None:
    _require("GEMINI_API_KEY", "CREWAI_MODEL", "GEOAPIFY_API_KEY", "SCRAPER_USER_AGENT")
    path = Path(__file__).parents[1] / "examples" / example_name
    assert main(["commerce", "--input", str(path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["proposal"]["status"] == "pending_budget_validation"
    assert payload["proposal"]["external_booking_created"] is False
