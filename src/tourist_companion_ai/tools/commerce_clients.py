"""Strict HTTP clients and normalizers for external commerce providers."""

from __future__ import annotations

import os
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import httpx

from tourist_companion_ai.commerce_schemas import (
    HotelOffer,
    HotelPolicyEvidence,
    HotelSearchRequest,
    RestaurantOption,
    RestaurantSearchRequest,
    SourceEvidence,
    utc_now,
)

MONEY = Decimal("0.01")
DEFAULT_UNRATED_STARS = 2


def _star_count(raw_stars: Any) -> int:
    """Map provider star metadata to a conservative estimate for unrated properties."""
    if raw_stars is None:
        return DEFAULT_UNRATED_STARS
    try:
        return max(1, min(int(raw_stars), 5))
    except (TypeError, ValueError):
        return DEFAULT_UNRATED_STARS


def _estimated_nightly_rate_lkr(stars: Any) -> Decimal:
    """Estimate a nightly room rate from star metadata using local reference pricing."""
    star_count = _star_count(stars)
    return Decimal(str(5000 + star_count * 2500)).quantize(MONEY, rounding=ROUND_HALF_UP)


def required_env(name: str) -> str:
    """Return a required non-empty environment variable or fail explicitly."""
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is required")
    return value


def _request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute one provider request and require a JSON object response."""
    with httpx.Client(timeout=30.0, follow_redirects=False) as client:
        response = client.request(
            method,
            url,
            headers=headers,
            params=params,
            data=data,
        )
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Provider request failed: {method} {url} returned {response.status_code}"
        ) from exc
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError(f"Provider returned a non-object response: {url}")
    return payload


def geocode_location(location: str) -> tuple[float, float, SourceEvidence]:
    """Resolve a location string through Geoapify and return its first exact result."""
    endpoint = "https://api.geoapify.com/v1/geocode/search"
    payload = _request_json(
        "GET",
        endpoint,
        params={
            "text": location,
            "format": "json",
            "limit": 1,
            "apiKey": required_env("GEOAPIFY_API_KEY"),
        },
    )
    results = payload.get("results")
    if not isinstance(results, list) or not results:
        raise RuntimeError(f"Geoapify could not resolve location: {location}")
    result = results[0]
    return (
        float(result["lat"]),
        float(result["lon"]),
        SourceEvidence(
            provider="geoapify",
            provider_id=str(result.get("place_id") or location),
            source_url=endpoint,
            retrieved_at=utc_now(),
        ),
    )


def search_hotel_offers(request: HotelSearchRequest | dict) -> list[HotelOffer]:
    """Search hotel offers using Geoapify with estimated local pricing."""
    if isinstance(request, dict):
        request = HotelSearchRequest(**request)
        
    latitude, longitude, geo_evidence = geocode_location(request.destination)
    
    endpoint = "https://api.geoapify.com/v2/places"
    payload = _request_json(
        "GET",
        endpoint,
        params={
            "categories": "accommodation.hotel,accommodation.guest_house",
            "filter": f"circle:{longitude},{latitude},{request.radius_km * 1000}",
            "bias": f"proximity:{longitude},{latitude}",
            "limit": request.result_limit * 2, # Fetch more to allow for filtering
            "apiKey": required_env("GEOAPIFY_API_KEY"),
        },
    )
    
    features = payload.get("features")
    if not isinstance(features, list):
        return []
        
    nights = Decimal((request.check_out_date - request.check_in_date).days)
    if nights <= 0:
        nights = Decimal("1")
        
    normalized: list[HotelOffer] = []
    retrieved_at = utc_now()
    
    for feature in features:
        props = feature.get("properties", {})
        hotel_name = props.get("name")
        if not hotel_name:
            continue
            
        hotel_id = props.get("place_id") or hotel_name.replace(" ", "-").lower()

        stars = props.get("stars")
        nightly = _estimated_nightly_rate_lkr(stars)
        if request.max_nightly_rate is not None and nightly > request.max_nightly_rate:
            continue

        total = (nightly * nights * Decimal(request.rooms)).quantize(MONEY)
        star_label = _star_count(stars)

        website = props.get("website", "")
        address_line2 = props.get("address_line2", "")

        normalized.append(
            HotelOffer(
                offer_id=f"offer-{hotel_id}",
                hotel_id=hotel_id,
                hotel_name=hotel_name,
                available=True,
                check_in_date=request.check_in_date,
                check_out_date=request.check_out_date,
                nightly_rate=nightly,
                total_price=total,
                currency=request.currency,
                room_description=f"Standard room ({star_label}-star estimated)",
                latitude=props.get("lat"),
                longitude=props.get("lon"),
                address=address_line2,
                policies=[], # Geoapify doesn't provide booking policies
                evidence=SourceEvidence(
                    provider="geoapify_estimated",
                    provider_id=hotel_id,
                    source_url=website if website else endpoint,
                    retrieved_at=retrieved_at,
                ),
            )
        )
        
        if len(normalized) >= request.result_limit:
            break
            
    return sorted(normalized, key=lambda offer: offer.total_price)



def search_restaurants(request: RestaurantSearchRequest | dict) -> list[RestaurantOption]:
    """Search Geoapify for restaurants and preserve provider-owned fields."""
    if isinstance(request, dict):
        request = RestaurantSearchRequest(**request)
        
    latitude, longitude, _ = geocode_location(request.location)
    endpoint = "https://api.geoapify.com/v2/places"
    categories = ["catering.restaurant"]
    categories.extend(f"catering.restaurant.{item.lower()}" for item in request.cuisine)
    params: dict[str, Any] = {
        "categories": ",".join(categories),
        "filter": f"circle:{longitude},{latitude},{request.radius_m}",
        "bias": f"proximity:{longitude},{latitude}",
        "limit": request.result_limit,
        "apiKey": required_env("GEOAPIFY_API_KEY"),
    }
    if request.wheelchair_accessible is True:
        params["conditions"] = "wheelchair.yes"
    payload = _request_json("GET", endpoint, params=params)
    features = payload.get("features")
    if not isinstance(features, list):
        raise RuntimeError("Geoapify restaurant response is missing features")
    retrieved_at = utc_now()
    output: list[RestaurantOption] = []
    for feature in features:
        properties = feature.get("properties") or {}
        coordinates = (feature.get("geometry") or {}).get("coordinates") or []
        if len(coordinates) < 2 or not properties.get("place_id"):
            continue
        name = properties.get("name")
        if not name:
            continue
        website = properties.get("website")
        output.append(
            RestaurantOption(
                place_id=str(properties["place_id"]),
                name=str(name),
                address=properties.get("formatted"),
                latitude=float(coordinates[1]),
                longitude=float(coordinates[0]),
                categories=[str(value) for value in properties.get("categories") or []],
                official_website=website if website else None,
                opening_hours=properties.get("opening_hours"),
                evidence=SourceEvidence(
                    provider="geoapify",
                    provider_id=str(properties["place_id"]),
                    source_url=endpoint,
                    retrieved_at=retrieved_at,
                ),
            )
        )
    return output


def resolve_hotel_details(offer: HotelOffer) -> dict[str, Any] | None:
    """Resolve exact-name hotel address and website fields through Geoapify."""
    if offer.latitude is None or offer.longitude is None:
        return None
    endpoint = "https://api.geoapify.com/v2/places"
    payload = _request_json(
        "GET",
        endpoint,
        params={
            "categories": "accommodation.hotel",
            "filter": f"circle:{offer.longitude},{offer.latitude},1000",
            "bias": f"proximity:{offer.longitude},{offer.latitude}",
            "name": offer.hotel_name,
            "limit": 5,
            "apiKey": required_env("GEOAPIFY_API_KEY"),
        },
    )
    normalized_target = "".join(character.lower() for character in offer.hotel_name if character.isalnum())
    for feature in payload.get("features") or []:
        properties = feature.get("properties") or {}
        candidate_name = str(properties.get("name") or "")
        normalized_candidate = "".join(
            character.lower() for character in candidate_name if character.isalnum()
        )
        website = properties.get("website")
        if normalized_candidate == normalized_target:
            return {
                "official_website": str(website) if website else None,
                "address": properties.get("formatted"),
                "latitude": properties.get("lat", offer.latitude),
                "longitude": properties.get("lon", offer.longitude),
            }
    return None


def query_pinecone_policies(
    question: str,
    *,
    hotel_id: str,
    provider: str,
) -> list[HotelPolicyEvidence]:
    """Query an integrated-embedding Pinecone index for approved policy text."""
    try:
        from pinecone import Pinecone
    except ImportError as exc:
        raise RuntimeError("The pinecone package is required for policy queries") from exc

    index_host = required_env("PINECONE_INDEX_HOST")
    namespace = required_env("PINECONE_NAMESPACE")
    index = Pinecone(api_key=required_env("PINECONE_API_KEY")).Index(host=index_host)
    response = index.search(
        namespace=namespace,
        query={
            "inputs": {"text": question},
            "top_k": 5,
            "filter": {"provider": {"$eq": provider}},
        },
        fields=["text", "hotel_id", "provider", "policy_type", "source_url"],
    )
    result = response.to_dict() if hasattr(response, "to_dict") else dict(response)
    hits = (result.get("result") or {}).get("hits") or []
    output: list[HotelPolicyEvidence] = []
    for hit in hits:
        fields = hit.get("fields") or {}
        if fields.get("hotel_id") not in (None, "", hotel_id, "triploop-general"):
            continue
        text = fields.get("text")
        source_url = fields.get("source_url")
        if not text or not source_url:
            continue
        output.append(
            HotelPolicyEvidence(
                hotel_id=hotel_id,
                text=str(text),
                policy_type=str(fields.get("policy_type") or "general"),
                evidence=SourceEvidence(
                    provider="pinecone",
                    provider_id=str(hit.get("_id") or hotel_id),
                    source_url=source_url,
                    retrieved_at=utc_now(),
                ),
            )
        )
    return output


def ingest_pinecone_policy(
    text: str,
    *,
    record_id: str,
    provider: str,
    hotel_id: str,
    policy_type: str,
    source_url: str,
) -> None:
    """Ingest one approved policy into a Pinecone integrated-embedding index."""
    if not text.strip():
        raise ValueError("policy text cannot be empty")
    try:
        from pinecone import Pinecone
    except ImportError as exc:
        raise RuntimeError("The pinecone package is required for policy ingestion") from exc
    index = Pinecone(api_key=required_env("PINECONE_API_KEY")).Index(
        host=required_env("PINECONE_INDEX_HOST")
    )
    index.upsert_records(
        required_env("PINECONE_NAMESPACE"),
        [
            {
                "_id": record_id,
                "text": text,
                "provider": provider,
                "hotel_id": hotel_id,
                "policy_type": policy_type,
                "source_url": source_url,
            }
        ],
    )
