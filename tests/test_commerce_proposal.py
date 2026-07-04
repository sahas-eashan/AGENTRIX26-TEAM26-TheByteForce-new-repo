from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from tourist_companion_ai.commerce_schemas import (
    CommerceEvidence,
    CommerceNarrative,
    HotelOffer,
    HotelSearchRequest,
    RestaurantOption,
    RestaurantSearchRequest,
    SourceEvidence,
)
from tourist_companion_ai.tools.commerce_tools import compose_booking_proposal


def source(provider: str, provider_id: str) -> SourceEvidence:
    return SourceEvidence(
        provider=provider,
        provider_id=provider_id,
        source_url="https://provider.example/api",
        retrieved_at=datetime.now(timezone.utc),
    )


def hotel_request() -> HotelSearchRequest:
    return HotelSearchRequest(
        request_id="hotel-1",
        destination="Ella",
        check_in_date=date(2026, 8, 10),
        check_out_date=date(2026, 8, 12),
        adults=2,
        rooms=1,
        currency="LKR",
    )


def test_hotel_proposal_uses_exact_provider_price_and_never_books() -> None:
    offer = HotelOffer(
        offer_id="offer-1",
        hotel_id="hotel-1",
        hotel_name="Evidence Hotel",
        available=True,
        check_in_date=date(2026, 8, 10),
        check_out_date=date(2026, 8, 12),
        nightly_rate=Decimal("10000.00"),
        total_price=Decimal("20000.00"),
        currency="LKR",
        evidence=source("geoapify_estimated", "offer-1"),
    )
    evidence = CommerceEvidence(request_id="hotel-1", hotel_offers=[offer])
    proposal = compose_booking_proposal(
        hotel_request(),
        evidence,
        CommerceNarrative(
            selected_provider_ids=["offer-1"],
            explanation="This offer matches the request.",
        ),
    )
    assert proposal.proposed_costs == {"hotel:offer-1": Decimal("20000.00")}
    assert proposal.status == "pending_budget_validation"
    assert proposal.external_booking_created is False


def test_unknown_hotel_offer_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown hotel"):
        compose_booking_proposal(
            hotel_request(),
            CommerceEvidence(request_id="hotel-1"),
            CommerceNarrative(selected_provider_ids=["invented"], explanation="Invalid"),
        )


def test_restaurant_without_explicit_menu_selection_has_no_budget_cost() -> None:
    request = RestaurantSearchRequest(
        request_id="food-1",
        location="Galle Fort",
        currency="LKR",
    )
    option = RestaurantOption(
        place_id="place-1",
        name="Official Restaurant",
        latitude=6.026,
        longitude=80.217,
        evidence=source("geoapify", "place-1"),
    )
    proposal = compose_booking_proposal(
        request,
        CommerceEvidence(request_id="food-1", restaurants=[option]),
        CommerceNarrative(selected_provider_ids=["place-1"], explanation="Nearby option"),
    )
    assert proposal.proposed_costs == {}
    assert proposal.budget_validation_ready is False

