"""Shared contracts exchanged by tools and agents."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ContractModel(BaseModel):
    """Base model that rejects accidental or misspelled fields."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TravellerType(StrEnum):
    """Whether the traveller is local to Sri Lanka or visiting internationally."""
    LOCAL = "local"
    FOREIGN = "foreign"


class TransportMode(StrEnum):
    """Supported transport modes used by the distance and cost specialist."""

    PUBLIC_TRANSPORT = "public_transport"
    TRAIN = "train"
    BUS = "bus"
    TAXI = "taxi"
    TUK_TUK = "tuk_tuk"
    PRIVATE_CAR = "private_car"
    MIXED = "mixed"


class RouteOptimization(StrEnum):
    """Objective used to rank candidate transport routes."""

    SHORTEST_DISTANCE = "shortest_distance"
    LOWEST_COST = "lowest_cost"
    FASTEST = "fastest"
    BALANCED = "balanced"


class DistanceDataSource(StrEnum):
    """Distance/cost evidence source requested by the caller."""

    REFERENCE_DATASET = "reference_dataset"
    LIVE_PROVIDER = "live_provider"


class BudgetStatus(StrEnum):
    """Safety classification assigned by deterministic budget calculations."""
    WITHIN_BUDGET = "within_budget"
    TIGHT = "tight"
    OVER_BUDGET = "over_budget"


class RiskLevel(StrEnum):
    """Severity levels shared by risk assessment agents."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskDecision(StrEnum):
    CONTINUE = "continue"
    MODIFY = "modify"
    REPLACE = "replace"


class ReplanTrigger(StrEnum):
    WEATHER = "weather"
    FEEDBACK = "feedback"
    BUDGET = "budget"
    TRANSPORT = "transport"
    MANUAL = "manual"


class CommunicationIntent(StrEnum):
    PRESENT_PLAN = "present_plan"
    PRESENT_REPLAN = "present_replan"
    ASK_FEEDBACK = "ask_feedback"
    EXPLAIN_BUDGET = "explain_budget"
    ALERT = "alert"
    GENERAL = "general"


class TouristProfile(ContractModel):
    """Validated preferences and constraints used to personalize a trip."""
    user_id: str = Field(min_length=1)
    nationality: str = Field(min_length=2)
    traveller_type: TravellerType
    budget: Decimal = Field(gt=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    trip_days: int = Field(ge=1, le=90)
    interests: list[str] = Field(min_length=1)
    travel_style: str = Field(min_length=1)
    disliked_activities: list[str] = Field(default_factory=list)
    food_preferences: list[str] = Field(default_factory=list)
    mobility_constraints: list[str] = Field(default_factory=list)
    previous_feedback: list[str] = Field(default_factory=list)

    @field_validator("interests", "disliked_activities", "food_preferences", "mobility_constraints")
    @classmethod
    def unique_values(cls, values: list[str]) -> list[str]:
        """Reject blank list entries and preserve only the first duplicate value."""
        if any(not value.strip() for value in values):
            raise ValueError("list values cannot be empty")
        return list(dict.fromkeys(values))


class ItineraryDraft(ContractModel):
    """One proposed itinerary day with cost and feasibility information."""
    day_number: int = Field(ge=1)
    city: str = Field(min_length=1)
    activities: list[str] = Field(min_length=1)
    transport: list[str] = Field(default_factory=list)
    hotel_area: str | None = None
    meal_suggestions: list[str] = Field(default_factory=list)
    estimated_cost: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    time_feasible: bool
    risk_notes: list[str] = Field(default_factory=list)


class PlanningRequest(ContractModel):
    """Structured trip-planning request consumed by the planning specialist."""

    user_id: str | None = Field(default=None, min_length=1)
    raw_request: str | None = Field(default=None, min_length=1)
    starting_point: str = Field(min_length=1)
    trip_days: int = Field(ge=1, le=30)
    budget: Decimal = Field(gt=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    interests: list[str] = Field(min_length=1)
    traveller_type: TravellerType = TravellerType.FOREIGN
    nationality: str | None = Field(default=None, min_length=2)
    travel_style: str = Field(default="balanced", min_length=1)
    disliked_activities: list[str] = Field(default_factory=list)
    food_preferences: list[str] = Field(default_factory=list)
    mobility_constraints: list[str] = Field(default_factory=list)
    transport_preference: str | None = Field(default=None, min_length=1)
    avoid_expensive_hotels: bool = False
    avoid_tiring_activities: bool = False
    original_budget: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    original_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    exchange_rate: Decimal | None = Field(default=None, gt=0)
    exchange_rate_source: str | None = Field(default=None, pattern=r"^https://")
    exchange_rate_updated_at: datetime | None = None

    @field_validator(
        "interests",
        "disliked_activities",
        "food_preferences",
        "mobility_constraints",
    )
    @classmethod
    def unique_planning_values(cls, values: list[str]) -> list[str]:
        """Reject blanks and preserve the first occurrence of each preference."""
        if any(not value.strip() for value in values):
            raise ValueError("list values cannot be empty")
        return list(dict.fromkeys(values))


class RouteLeg(ContractModel):
    """One authoritative inter-city movement in a draft itinerary."""

    day_number: int = Field(ge=1)
    origin: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    transport_mode: str = Field(min_length=1)
    distance_km: Decimal = Field(ge=0, decimal_places=2)
    travel_hours: Decimal = Field(ge=0, decimal_places=2)
    estimated_cost: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    time_feasible: bool
    notes: list[str] = Field(default_factory=list)


class DistanceCostRequest(ContractModel):
    """Structured request for route discovery and transport-cost comparison."""

    origin: str = Field(min_length=1)
    destination: str | None = Field(default=None, min_length=1)
    candidate_destinations: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    traveller_type: TravellerType = TravellerType.FOREIGN
    transport_preference: TransportMode | None = None
    preferred_vehicle_type: str | None = Field(default=None, min_length=1)
    required_features: list[str] = Field(default_factory=list)
    optimization: RouteOptimization = RouteOptimization.BALANCED
    max_budget: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    max_travel_hours: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    travellers: int = Field(default=1, ge=1, le=20)
    luggage: bool = False
    avoid_tiring_route: bool = False
    surge_multiplier: Decimal = Field(default=Decimal("1.00"), ge=1, decimal_places=2)
    currency: str = Field(default="LKR", pattern=r"^[A-Z]{3}$")
    data_source: DistanceDataSource = DistanceDataSource.REFERENCE_DATASET

    @field_validator("candidate_destinations", "interests", "required_features")
    @classmethod
    def unique_distance_cost_values(cls, values: list[str]) -> list[str]:
        """Reject blanks and preserve unique routing preferences."""
        if any(not value.strip() for value in values):
            raise ValueError("list values cannot be empty")
        return list(dict.fromkeys(values))


class FareBreakdown(ContractModel):
    """Deterministic components of one private ride fare estimate."""

    vehicle_type: str = Field(min_length=1)
    base_fare: Decimal = Field(ge=0, decimal_places=2)
    distance_charge: Decimal = Field(ge=0, decimal_places=2)
    time_charge: Decimal = Field(ge=0, decimal_places=2)
    subtotal: Decimal = Field(ge=0, decimal_places=2)
    surge_multiplier: Decimal = Field(ge=1, decimal_places=2)
    final_total: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class RouteSegment(ContractModel):
    """One transport-mode segment within a complete route option."""

    origin: str = Field(min_length=1)
    destination: str = Field(min_length=1)
    transport_mode: TransportMode
    distance_km: Decimal = Field(ge=0, decimal_places=2)
    travel_hours: Decimal = Field(ge=0, decimal_places=2)
    estimated_cost: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    service_notes: list[str] = Field(default_factory=list)
    fare_breakdown: FareBreakdown | None = None


class TransportOption(ContractModel):
    """Complete route, timing, price, comfort, and feasibility evidence."""

    label: str = Field(min_length=1)
    route_summary: str = Field(min_length=1)
    path: list[str] = Field(min_length=2)
    segments: list[RouteSegment] = Field(min_length=1)
    total_distance_km: Decimal = Field(ge=0, decimal_places=2)
    total_travel_hours: Decimal = Field(ge=0, decimal_places=2)
    total_estimated_cost: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    comfort_level: str = Field(min_length=1)
    selected_vehicle_type: str | None = None
    available_vehicle_ids: list[str] = Field(default_factory=list)
    recommended_for: list[str] = Field(default_factory=list)
    constraints_or_warnings: list[str] = Field(default_factory=list)
    feasible: bool


class NearbyLocation(ContractModel):
    """Nearby destination paired with its best matching route option."""

    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    interests: list[str] = Field(default_factory=list)
    best_option: TransportOption


class DistanceCostResponse(ContractModel):
    """Authoritative distance and cost evaluation returned to other agents."""

    request_summary: str = Field(min_length=1)
    nearby_locations: list[NearbyLocation] = Field(default_factory=list)
    transport_options: list[TransportOption] = Field(default_factory=list)
    recommended_option: int | None = Field(default=None, ge=0)
    explanation: str = Field(min_length=1)
    warnings: list[str] = Field(default_factory=list)
    data_source: str = Field(default="reference_dataset")
    agent_explanation: str | None = None
    agent_recommendations: list[str] = Field(default_factory=list)

    @field_validator("recommended_option")
    @classmethod
    def route_option_must_exist(cls, value: int | None, info) -> int | None:
        """Ensure the recommended index identifies a returned route option."""
        options = info.data.get("transport_options", [])
        if value is not None and value >= len(options):
            raise ValueError("recommended_option must index a transport option")
        return value


class BudgetDecision(ContractModel):
    """Authoritative result produced by deterministic budget validation."""
    total_budget: Decimal = Field(gt=0, decimal_places=2)
    already_spent: Decimal = Field(ge=0, decimal_places=2)
    remaining_budget: Decimal = Field(decimal_places=2)
    proposed_cost: Decimal = Field(ge=0, decimal_places=2)
    emergency_reserve: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    status: BudgetStatus
    trade_off_suggestions: list[str] = Field(default_factory=list)


class TradeOffOption(ContractModel):
    """Named category adjustments; negative amounts reduce a cost."""

    name: str = Field(min_length=1)
    adjustments: dict[str, Decimal] = Field(min_length=1)


class BudgetScenario(ContractModel):
    """Complete input accepted by the Budget Guardian agent."""
    total_budget: Decimal = Field(gt=0, decimal_places=2)
    already_spent: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    proposed_costs: dict[str, Decimal] = Field(min_length=1)
    emergency_reserve: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    days_left: int | None = Field(default=None, ge=1)
    trade_off_options: list[TradeOffOption] = Field(default_factory=list)

    @field_validator("proposed_costs")
    @classmethod
    def costs_must_be_valid(cls, costs: dict[str, Decimal]) -> dict[str, Decimal]:
        """Ensure proposed cost categories are named and never negative."""
        if any(not name.strip() for name in costs):
            raise ValueError("cost category names cannot be empty")
        if any(cost < 0 for cost in costs.values()):
            raise ValueError("proposed costs cannot be negative")
        return costs


class TradeOffEvaluation(ContractModel):
    """Calculated financial outcome of applying one named trade-off."""
    name: str
    adjusted_costs: dict[str, Decimal]
    decision: BudgetDecision


class BudgetGuardianResponse(ContractModel):
    """Final response combining deterministic figures with agent-written guidance."""
    decision: BudgetDecision
    explanation: str = Field(min_length=1)
    recommended_actions: list[str] = Field(default_factory=list)
    compared_alternatives: list[TradeOffEvaluation] = Field(default_factory=list)


class BudgetGuardianNarrative(ContractModel):
    """Language-model-owned portion of a Budget Guardian response."""

    explanation: str = Field(min_length=1)
    recommended_actions: list[str] = Field(default_factory=list)


class PlanningAgentResponse(ContractModel):
    """Authoritative draft itinerary with budget and feasibility validation."""

    request_summary: str = Field(min_length=1)
    draft_itinerary: list[ItineraryDraft] = Field(min_length=1)
    route_legs: list[RouteLeg] = Field(default_factory=list)
    personalization_notes: list[str] = Field(default_factory=list)
    feasibility_warnings: list[str] = Field(default_factory=list)
    budget_decision: BudgetDecision
    budget_explanation: str = Field(min_length=1)
    budget_recommended_actions: list[str] = Field(default_factory=list)
    is_final_confirmation: bool = False
    planning_explanation: str | None = None
    planning_recommendations: list[str] = Field(default_factory=list)


class PlanningNarrative(ContractModel):
    """Language-model-owned review of an authoritative itinerary draft."""

    explanation: str = Field(min_length=1)
    recommendations: list[str] = Field(default_factory=list)


class DistanceCostNarrative(ContractModel):
    """Language-model-owned explanation of deterministic route evidence."""

    explanation: str = Field(min_length=1)
    recommendations: list[str] = Field(default_factory=list)


class RiskReport(ContractModel):
    """Structured environmental, safety, attraction, and cultural risk assessment."""
    weather_status: str
    safety_status: str
    attraction_status: str
    cultural_notes: list[str] = Field(default_factory=list)
    risk_level: RiskLevel
    recommended_action: str = Field(min_length=1)


class LiveContextRiskRequest(ContractModel):
    location: str = Field(min_length=1)
    activity: str | None = Field(default=None, min_length=1)
    attraction: str | None = Field(default=None, min_length=1)
    target_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    traveller_type: TravellerType = TravellerType.FOREIGN
    mobility_constraints: list[str] = Field(default_factory=list)
    risk_tolerance: RiskLevel = RiskLevel.MEDIUM
    transport_route: str | None = Field(default=None, min_length=1)
    raw_request: str | None = Field(default=None, min_length=1)

    @field_validator("mobility_constraints")
    @classmethod
    def unique_mobility_constraints(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("list values cannot be empty")
        return list(dict.fromkeys(values))


class ContextFinding(ContractModel):
    source: str = Field(min_length=1)
    status: str = Field(min_length=1)
    risk_level: RiskLevel
    notes: list[str] = Field(default_factory=list)


class LiveContextRiskResponse(ContractModel):
    request_summary: str = Field(min_length=1)
    findings: list[ContextFinding] = Field(default_factory=list)
    risk_report: RiskReport
    decision: RiskDecision
    should_replan: bool
    recommended_actions: list[str] = Field(min_length=1)
    data_source: str = Field(default="mock")


class ReplanOption(ContractModel):
    """A replacement-plan option and its cost difference from the original."""
    description: str = Field(min_length=1)
    cost_difference: Decimal = Field(decimal_places=2)


class ReplanProposal(ContractModel):
    """Alternatives and recommendation produced when an itinerary must change."""
    reason_for_replan: str = Field(min_length=1)
    original_plan_problem: str = Field(min_length=1)
    alternative_options: list[ReplanOption] = Field(min_length=1)
    recommended_option: int = Field(ge=0)

    @field_validator("recommended_option")
    @classmethod
    def option_must_exist(cls, value: int, info) -> int:
        """Ensure the recommended index identifies an available alternative."""
        options = info.data.get("alternative_options", [])
        if value >= len(options):
            raise ValueError("recommended_option must index an alternative option")
        return value


class TripProgressSnapshot(ContractModel):
    trip_id: str = Field(min_length=1)
    current_day: int = Field(ge=1)
    location: str = Field(min_length=1)
    completed_activities: list[str] = Field(default_factory=list)
    upcoming_activities: list[str] = Field(default_factory=list)
    remaining_days: int = Field(ge=0)


class UserFeedbackSignal(ContractModel):
    activity_or_location: str = Field(min_length=1)
    rating: str = Field(min_length=1)
    star_rating: int | None = Field(default=None, ge=1, le=5)
    reason: str = Field(min_length=1)
    sentiment: str = Field(min_length=1)


class BudgetStatusSnapshot(ContractModel):
    trip_id: str | None = Field(default=None, min_length=1)
    total_budget: Decimal = Field(gt=0, decimal_places=2)
    spent_to_date: Decimal = Field(ge=0, decimal_places=2)
    planned_remaining_cost: Decimal = Field(ge=0, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    emergency_reserve: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=2)


class MonitoringReplanRequest(ContractModel):
    trip_id: str = Field(default="demo-trip-001", min_length=1)
    raw_request: str | None = Field(default=None, min_length=1)
    trigger: ReplanTrigger = ReplanTrigger.MANUAL
    location: str | None = Field(default=None, min_length=1)
    activity: str | None = Field(default=None, min_length=1)
    target_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    feedback: UserFeedbackSignal | None = None
    activity_feedback: list[UserFeedbackSignal] = Field(default_factory=list)
    budget_status: BudgetStatusSnapshot | None = None
    trip_progress: TripProgressSnapshot | None = None


class ItineraryUpdate(ContractModel):
    trip_id: str = Field(min_length=1)
    affected_days: list[int] = Field(min_length=1)
    updated_days: list[ItineraryDraft] = Field(min_length=1)
    update_summary: str = Field(min_length=1)


class NotificationMessage(ContractModel):
    channel: str = Field(min_length=1)
    title: str = Field(min_length=1)
    message: str = Field(min_length=1)
    requires_user_confirmation: bool = True


class MonitoringReplanResponse(ContractModel):
    trigger: ReplanTrigger
    trip_progress: TripProgressSnapshot
    reason_for_replan: str = Field(min_length=1)
    risk_report: RiskReport | None = None
    budget_decision: BudgetDecision
    replan_proposal: ReplanProposal
    itinerary_update: ItineraryUpdate
    notification: NotificationMessage
    should_replan: bool
    agent_explanation: str | None = None
    agent_recommendations: list[str] = Field(default_factory=list)


class MonitoringReplanNarrative(ContractModel):
    explanation: str = Field(min_length=1)
    recommendations: list[str] = Field(default_factory=list)


class CommunicationRequest(ContractModel):
    intent: CommunicationIntent
    audience: TravellerType = TravellerType.FOREIGN
    source_payload: dict = Field(default_factory=dict)
    tone: str = Field(default="clear and polite", min_length=1)
    language: str = Field(default="en", min_length=2)
    max_questions: int = Field(default=2, ge=1, le=5)


class CommunicationResponse(ContractModel):
    intent: CommunicationIntent
    message: str = Field(min_length=1)
    questions: list[str] = Field(default_factory=list)
    confirmation_required: bool
    alert_level: RiskLevel = RiskLevel.LOW
    language: str = Field(default="en", min_length=2)


class CommunicationNarrative(ContractModel):
    message: str = Field(min_length=1)
    questions: list[str] = Field(default_factory=list)
