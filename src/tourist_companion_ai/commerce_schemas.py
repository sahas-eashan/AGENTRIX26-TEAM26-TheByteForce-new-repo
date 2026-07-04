"""Strict contracts for the proposal-only Booking & Commerce Agent."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Any, Literal, TypeAlias

from pydantic import AnyHttpUrl, Field, TypeAdapter, field_validator, model_validator

from tourist_companion_ai.schemas import ContractModel


class SourceEvidence(ContractModel):
    """Provenance attached to every externally retrieved commerce fact."""

    provider: str = Field(min_length=1)
    provider_id: str = Field(min_length=1)
    source_url: AnyHttpUrl
    retrieved_at: datetime

    @field_validator("retrieved_at")
    @classmethod
    def timestamp_must_be_aware(cls, value: datetime) -> datetime:
        """Reject ambiguous timestamps without timezone information."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("retrieved_at must include timezone information")
        return value


class HotelSearchRequest(ContractModel):
    """Validated request for live hotel offers."""

    request_type: Literal["hotel"] = "hotel"
    request_id: str = Field(min_length=1)
    destination: str = Field(min_length=2)
    check_in_date: date
    check_out_date: date
    adults: int = Field(ge=1, le=9)
    rooms: int = Field(ge=1, le=9)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    max_nightly_rate: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    radius_km: int = Field(default=20, ge=1, le=300)
    preferences: list[str] = Field(default_factory=list)
    policy_question: str | None = None
    result_limit: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def dates_are_ordered(self) -> "HotelSearchRequest":
        """Require a valid stay interval with check-out after check-in."""
        if self.check_out_date <= self.check_in_date:
            raise ValueError("check_out_date must be after check_in_date")
        return self


class RestaurantSearchRequest(ContractModel):
    """Validated request for restaurant discovery around a location."""

    request_type: Literal["restaurant"] = "restaurant"
    request_id: str = Field(min_length=1)
    location: str = Field(min_length=2)
    radius_m: int = Field(default=3000, ge=100, le=50000)
    cuisine: list[str] = Field(default_factory=list)
    dietary_requirements: list[str] = Field(default_factory=list)
    wheelchair_accessible: bool | None = None
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    max_meal_price: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    result_limit: int = Field(default=5, ge=1, le=10)


CommerceRequest: TypeAlias = Annotated[
    HotelSearchRequest | RestaurantSearchRequest,
    Field(discriminator="request_type"),
]
COMMERCE_REQUEST_ADAPTER = TypeAdapter(CommerceRequest)


class HotelPolicyEvidence(ContractModel):
    """Provider or approved-document evidence about a hotel policy."""

    hotel_id: str
    text: str = Field(min_length=1)
    policy_type: str = Field(min_length=1)
    evidence: SourceEvidence


class HotelOffer(ContractModel):
    """Normalized Geoapify hotel offer enriched with permitted metadata."""

    offer_id: str
    hotel_id: str
    hotel_name: str
    available: bool
    check_in_date: date
    check_out_date: date
    nightly_rate: Decimal = Field(ge=0, decimal_places=2)
    total_price: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    room_description: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    address: str | None = None
    official_website: AnyHttpUrl | None = None
    image_url: AnyHttpUrl | None = None
    image_source_url: AnyHttpUrl | None = None
    policies: list[HotelPolicyEvidence] = Field(default_factory=list)
    evidence: SourceEvidence


class MenuPriceEvidence(ContractModel):
    """An explicit menu item price extracted from an official restaurant page."""

    item_name: str = Field(min_length=1)
    price: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    evidence: SourceEvidence


class RestaurantOption(ContractModel):
    """Normalized Geoapify restaurant with optional official menu evidence."""

    place_id: str
    name: str
    address: str | None = None
    latitude: float
    longitude: float
    categories: list[str] = Field(default_factory=list)
    official_website: AnyHttpUrl | None = None
    opening_hours: str | None = None
    menu_prices: list[MenuPriceEvidence] = Field(default_factory=list)
    evidence: SourceEvidence


class CommerceEvidence(ContractModel):
    """Immutable provider facts supplied to the CrewAI reasoning step."""

    request_id: str
    hotel_offers: list[HotelOffer] = Field(default_factory=list)
    restaurants: list[RestaurantOption] = Field(default_factory=list)
    retrieval_notes: list[str] = Field(default_factory=list)


class CommerceNarrative(ContractModel):
    """The only Booking & Commerce fields authored by the language model."""

    selected_provider_ids: list[str] = Field(default_factory=list)
    explanation: str = Field(min_length=1)
    recommendations: list[str] = Field(default_factory=list)


class BookingProposal(ContractModel):
    """Non-binding proposal awaiting separate budget validation and confirmation."""

    proposal_id: str
    request_id: str
    selected_provider_ids: list[str]
    proposed_costs: dict[str, Decimal] = Field(default_factory=dict)
    currency: str
    status: Literal["pending_budget_validation"] = "pending_budget_validation"
    external_booking_created: Literal[False] = False
    budget_validation_ready: bool
    created_at: datetime


class CommerceResponse(ContractModel):
    """Final response combining exact provider evidence with CrewAI recommendations."""

    evidence: CommerceEvidence
    proposal: BookingProposal
    explanation: str
    recommendations: list[str] = Field(default_factory=list)


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp for source evidence."""
    return datetime.now(timezone.utc)


def parse_commerce_request_json(value: str) -> CommerceRequest:
    """Validate JSON against the discriminated commerce request union."""
    return COMMERCE_REQUEST_ADAPTER.validate_json(value)
