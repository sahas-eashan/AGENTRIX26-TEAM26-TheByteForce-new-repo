"""CrewAI decorator tools for authoritative commerce provider operations."""

from crewai.tools import tool

from tourist_companion_ai.commerce_schemas import (
    BookingProposal,
    CommerceEvidence,
    CommerceNarrative,
    CommerceRequest,
    HotelOffer,
    HotelSearchRequest,
    RestaurantOption,
    RestaurantSearchRequest,
)
from tourist_companion_ai.tools.commerce_clients import (
    query_pinecone_policies,
    resolve_hotel_details,
    search_hotel_offers,
    search_restaurants,
)
from tourist_companion_ai.tools.official_site_scraper import (
    extract_image_url,
    extract_menu_prices,
    fetch_permitted_html,
)


@tool("search_hotel_offers")
def search_hotel_offers_tool(request: HotelSearchRequest) -> str:
    """Search Geoapify accommodation and return validated hotel offers."""
    return "[" + ",".join(item.model_dump_json() for item in search_hotel_offers(request)) + "]"


@tool("query_hotel_policy")
def query_hotel_policy_tool(question: str, hotel_id: str, provider: str) -> str:
    """Retrieve approved policy evidence from the configured Pinecone index."""
    policies = query_pinecone_policies(question, hotel_id=hotel_id, provider=provider)
    return "[" + ",".join(item.model_dump_json() for item in policies) + "]"


def _enrich_hotel(offer: HotelOffer) -> HotelOffer:
    """Resolve an official hotel website and extract its permitted image metadata."""
    details = resolve_hotel_details(offer)
    if details is None:
        return offer
    website = details.get("official_website")
    if website is None:
        return offer.model_copy(update=details)
    html, page_url = fetch_permitted_html(website)
    image_url = extract_image_url(html, page_url)
    return offer.model_copy(
        update={
            **details,
            "image_url": image_url,
            "image_source_url": page_url if image_url else None,
        }
    )


@tool("enrich_hotel")
def enrich_hotel_tool(offer: HotelOffer) -> str:
    """Resolve an official hotel website and extract its permitted image metadata."""
    return _enrich_hotel(offer).model_dump_json()


@tool("search_restaurants")
def search_restaurants_tool(request: RestaurantSearchRequest) -> str:
    """Search Geoapify for restaurant options around the requested location."""
    return "[" + ",".join(item.model_dump_json() for item in search_restaurants(request)) + "]"


def _extract_official_menu(option: RestaurantOption, currency: str) -> RestaurantOption:
    """Extract explicit menu prices from the restaurant's own permitted website."""
    if option.official_website is None:
        return option
    html, page_url = fetch_permitted_html(str(option.official_website))
    menu_prices = extract_menu_prices(
        html,
        page_url,
        provider_id=option.place_id,
        requested_currency=currency,
    )
    return option.model_copy(update={"menu_prices": menu_prices})


@tool("extract_official_menu")
def extract_official_menu_tool(option: RestaurantOption, currency: str) -> str:
    """Extract explicit menu prices from the restaurant's own permitted website."""
    return _extract_official_menu(option, currency).model_dump_json()


@tool("create_booking_proposal")
def create_booking_proposal_tool(
    request: HotelSearchRequest | RestaurantSearchRequest,
    evidence: CommerceEvidence,
    narrative: CommerceNarrative,
) -> str:
    """Build a non-binding proposal from exact provider IDs and prices."""
    return compose_booking_proposal(request, evidence, narrative).model_dump_json()


def collect_commerce_evidence(request: CommerceRequest) -> CommerceEvidence:
    """Invoke the decorated provider tools and retain transparent retrieval notes."""
    notes: list[str] = []
    if isinstance(request, HotelSearchRequest):
        raw_offers = search_hotel_offers_tool.run(request=request)
        offers = [HotelOffer.model_validate_json(value) for value in _split_json_array(raw_offers)]
        enriched: list[HotelOffer] = []
        for offer in offers:
            try:
                enriched_offer = _enrich_hotel(offer)
            except (RuntimeError, ValueError) as exc:
                notes.append(f"Hotel {offer.hotel_id} enrichment unavailable: {exc}")
                enriched_offer = offer
            if request.policy_question:
                from tourist_companion_ai.commerce_schemas import HotelPolicyEvidence

                policies: list[HotelPolicyEvidence] = []
                for provider in ("triploop",):
                    policies_json = query_hotel_policy_tool.run(
                        question=request.policy_question,
                        hotel_id=offer.hotel_id,
                        provider=provider,
                    )
                    policies.extend(
                        HotelPolicyEvidence.model_validate_json(value)
                        for value in _split_json_array(policies_json)
                    )
                enriched_offer = enriched_offer.model_copy(
                    update={"policies": [*enriched_offer.policies, *policies]}
                )
            enriched.append(enriched_offer)
        return CommerceEvidence(
            request_id=request.request_id,
            hotel_offers=enriched,
            retrieval_notes=notes,
        )

    raw_restaurants = search_restaurants_tool.run(request=request)
    restaurants = [
        RestaurantOption.model_validate_json(value)
        for value in _split_json_array(raw_restaurants)
    ]
    enriched_restaurants: list[RestaurantOption] = []
    for option in restaurants:
        if option.official_website is None:
            notes.append(f"Restaurant {option.place_id} has no official website for menu evidence")
            enriched_restaurants.append(option)
            continue
        try:
            enriched_restaurants.append(
                _extract_official_menu(option, request.currency)
            )
        except (RuntimeError, ValueError) as exc:
            notes.append(f"Restaurant {option.place_id} menu unavailable: {exc}")
            enriched_restaurants.append(option)
    return CommerceEvidence(
        request_id=request.request_id,
        restaurants=enriched_restaurants,
        retrieval_notes=notes,
    )


def compose_booking_proposal(
    request: CommerceRequest,
    evidence: CommerceEvidence,
    narrative: CommerceNarrative,
) -> BookingProposal:
    """Validate model selections and attach only authoritative provider costs."""
    selected = list(dict.fromkeys(narrative.selected_provider_ids))
    proposed_costs = {}
    if isinstance(request, HotelSearchRequest):
        available = {offer.offer_id: offer for offer in evidence.hotel_offers}
        unknown = set(selected) - set(available)
        if unknown:
            raise ValueError(f"Unknown hotel offer IDs selected: {sorted(unknown)}")
        if len(selected) > 1:
            raise ValueError("A hotel proposal can select at most one offer")
        if selected:
            offer = available[selected[0]]
            proposed_costs[f"hotel:{offer.offer_id}"] = offer.total_price
    else:
        available = {option.place_id for option in evidence.restaurants}
        unknown = set(selected) - available
        if unknown:
            raise ValueError(f"Unknown restaurant IDs selected: {sorted(unknown)}")

    from tourist_companion_ai.commerce_schemas import utc_now

    return BookingProposal(
        proposal_id=f"proposal-{request.request_id}",
        request_id=request.request_id,
        selected_provider_ids=selected,
        proposed_costs=proposed_costs,
        currency=request.currency,
        budget_validation_ready=bool(proposed_costs),
        created_at=utc_now(),
    )


def _split_json_array(value: str) -> list[str]:
    """Convert a tool JSON array into standalone JSON object strings."""
    import json

    decoded = json.loads(value)
    if not isinstance(decoded, list):
        raise ValueError("Commerce tool did not return a JSON array")
    return [json.dumps(item) for item in decoded]
