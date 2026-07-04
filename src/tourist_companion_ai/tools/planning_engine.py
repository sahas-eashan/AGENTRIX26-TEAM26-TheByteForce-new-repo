"""Deterministic planning helpers backed by a local travel reference dataset."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from tourist_companion_ai.schemas import (
    BudgetGuardianResponse,
    BudgetScenario,
    BudgetStatus,
    ItineraryDraft,
    PlanningAgentResponse,
    PlanningRequest,
    RouteLeg,
    TouristProfile,
    TravellerType,
)
from tourist_companion_ai.security import redact_text
from tourist_companion_ai.tools.travel_rag_engine import destination_rag_scores

MONEY = Decimal("0.01")
DEFAULT_DATA_PATH = Path(__file__).resolve().parents[3] / "data" / "planning_mock_data.json"

KNOWN_INTERESTS = {
    "beach": "beaches",
    "beaches": "beaches",
    "wildlife": "wildlife",
    "local food": "local food",
    "food": "local food",
    "culture": "culture",
    "tea estates": "tea estates",
    "tea estate": "tea estates",
    "scenic trains": "scenic trains",
    "scenic train": "scenic trains",
    "hiking": "hiking",
}
SUPPORTED_INPUT_CURRENCIES = (
    "USD",
    "EUR",
    "GBP",
    "AUD",
    "CAD",
    "INR",
    "JPY",
    "CNY",
    "SGD",
    "CHF",
    "AED",
)


BudgetRunner = Callable[[BudgetScenario], BudgetGuardianResponse]
CurrencyConverter = Callable[[Decimal, str, str], Any]


def _money(value: Decimal | int | float | str) -> Decimal:
    """Normalize a monetary value using two-decimal commercial rounding."""
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def _normalized(value: str) -> str:
    """Normalize free text for case-insensitive matching."""
    return re.sub(r"\s+", " ", value.strip().lower())


def _unique(values: list[str]) -> list[str]:
    """Deduplicate non-empty strings while preserving input order."""
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = value.strip()
        key = _normalized(cleaned)
        if cleaned and key not in seen:
            result.append(cleaned)
            seen.add(key)
    return result


@lru_cache(maxsize=1)
def _load_default_data() -> dict[str, Any]:
    """Load and cache the bundled planning reference dataset."""
    return json.loads(DEFAULT_DATA_PATH.read_text(encoding="utf-8"))


def load_planning_data(path: Path | None = None) -> dict[str, Any]:
    """Load planning reference data from the default or explicit path."""
    if path is None:
        return _load_default_data()
    return json.loads(path.read_text(encoding="utf-8"))


def parse_planning_prompt(
    prompt: str,
    user_id: str | None = None,
    currency_converter: CurrencyConverter | None = None,
) -> PlanningRequest:
    """Convert a complete demo prompt into a strict planning request without guessing."""
    safe_prompt = redact_text(prompt, max_chars=2_000)
    text = _normalized(prompt)
    days_match = re.search(r"(\d+)\s*-\s*day|(\d+)\s+day", text)
    if not days_match:
        raise ValueError("planning prompt must include the number of trip days")
    trip_days = int(next(group for group in days_match.groups() if group))

    budget_match = re.search(r"lkr\s*([\d,]+(?:\.\d+)?)", text)
    conversion = None
    if budget_match:
        budget = _money(budget_match.group(1).replace(",", ""))
    else:
        currency_pattern = "|".join(code.lower() for code in SUPPORTED_INPUT_CURRENCIES)
        foreign_match = (
            re.search(r"\$\s*([\d,]+(?:\.\d+)?)", text)
            or re.search(r"([\d,]+(?:\.\d+)?)\s*\$", text)
            or re.search(
                rf"\b({currency_pattern})\s*([\d,]+(?:\.\d+)?)",
                text,
            )
        )
        if not foreign_match:
            raise ValueError("planning prompt must include an explicit currency and budget")
        if len(foreign_match.groups()) == 2:
            source_currency = foreign_match.group(1).upper()
            source_amount = _money(foreign_match.group(2).replace(",", ""))
        else:
            source_currency = "USD"
            source_amount = _money(foreign_match.group(1).replace(",", ""))
        if source_currency == "LKR":
            budget = source_amount
        else:
            if currency_converter is None:
                from tourist_companion_ai.tools.currency_conversion import convert_currency

                currency_converter = convert_currency
            conversion = currency_converter(source_amount, source_currency, "LKR")
            budget = _money(conversion.converted_amount)

    start_match = re.search(
        r"(?:starting from|start(?:ing)? at|from)\s+([a-z][a-z .'-]*?)(?=\s+(?:with|for|on|and|under|budget)\b|[,.]|$)",
        text,
    )
    if not start_match:
        raise ValueError("planning prompt must include a starting point")
    starting_point = start_match.group(1).strip().title()

    interests: list[str] = []
    for phrase, canonical in KNOWN_INTERESTS.items():
        if phrase in text:
            interests.append(canonical)
    if not interests:
        raise ValueError("planning prompt must include at least one supported interest")

    travel_style = "balanced"
    if "low-budget" in text or "low budget" in text or "budget trip" in text:
        travel_style = "budget"
    elif "comfortable" in text:
        travel_style = "comfortable"

    traveller_type = TravellerType.FOREIGN
    if "local tourist" in text or "sri lankan tourist" in text:
        traveller_type = TravellerType.LOCAL
    elif "foreign tourist" in text:
        traveller_type = TravellerType.FOREIGN

    transport_preference = None
    if "public transport" in text:
        transport_preference = "public transport"

    return PlanningRequest(
        user_id=user_id,
        raw_request=safe_prompt,
        starting_point=starting_point,
        trip_days=trip_days,
        budget=budget,
        currency="LKR",
        interests=_unique(interests),
        traveller_type=traveller_type,
        travel_style=travel_style,
        disliked_activities=["expensive hotels"] if "avoid expensive hotels" in text else [],
        food_preferences=["local cuisine"] if "local food" in text or "food" in text else [],
        mobility_constraints=["avoid tiring days"]
        if "avoid very tiring" in text or "avoid tiring" in text
        else [],
        transport_preference=transport_preference,
        avoid_expensive_hotels="avoid expensive hotels" in text,
        avoid_tiring_activities="avoid very tiring" in text or "avoid tiring" in text,
        original_budget=conversion.original_amount if conversion else None,
        original_currency=conversion.base_currency if conversion else None,
        exchange_rate=conversion.exchange_rate if conversion else None,
        exchange_rate_source=conversion.source_url if conversion else None,
        exchange_rate_updated_at=conversion.provider_updated_at if conversion else None,
    )


def read_profile(user_id: str, data: dict[str, Any] | None = None) -> TouristProfile | None:
    """Return a stored tourist profile from Supabase or the reference dataset."""
    try:
        from tourist_companion_ai.db.config import is_supabase_configured
        from tourist_companion_ai.db.repositories import UserDataRepository

        if is_supabase_configured():
            profile = UserDataRepository().get_profile(user_id)
            if profile is not None:
                return profile
    except (RuntimeError, ValueError):
        pass
    for profile in (data or load_planning_data())["profiles"]:
        if profile["user_id"] == user_id:
            return TouristProfile.model_validate(profile)
    return None


def read_user_context(user_id: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read consented user-context signals from Supabase or the reference dataset."""
    try:
        from tourist_companion_ai.db.config import is_supabase_configured
        from tourist_companion_ai.db.repositories import UserDataRepository

        if is_supabase_configured():
            context = UserDataRepository().get_user_context(user_id)
            if context:
                return context
    except (RuntimeError, ValueError):
        pass
    for context in (data or load_planning_data())["proxy_user_contexts"]:
        if context["user_id"] == user_id:
            return dict(context)
    return {}


def merge_preference_memory(
    request: PlanningRequest,
    profile: TouristProfile | None = None,
    proxy_context: dict[str, Any] | None = None,
) -> PlanningRequest:
    """Merge explicit request data with profile and consented context signals."""
    proxy_context = proxy_context or {}
    interests = list(request.interests)
    if profile:
        interests.extend(profile.interests)
    interests.extend(proxy_context.get("inferred_interests", []))

    food_preferences = list(request.food_preferences)
    if profile:
        food_preferences.extend(profile.food_preferences)
    food_preferences.extend(proxy_context.get("food_signals", []))

    disliked_activities = list(request.disliked_activities)
    if profile:
        disliked_activities.extend(profile.disliked_activities)

    mobility_constraints = list(request.mobility_constraints)
    if profile:
        mobility_constraints.extend(profile.mobility_constraints)

    travel_style = request.travel_style
    if travel_style == "balanced":
        travel_style = proxy_context.get("travel_style_hint") or (
            profile.travel_style if profile else travel_style
        )

    daily_budget = request.budget / Decimal(request.trip_days)
    if request.avoid_expensive_hotels or daily_budget < Decimal("25000"):
        travel_style = "budget"

    transport_preference = request.transport_preference or proxy_context.get(
        "transport_preference"
    )
    if not transport_preference:
        if "budget" in travel_style or daily_budget < Decimal("35000"):
            transport_preference = "public transport"
        else:
            transport_preference = "private car"

    return request.model_copy(
        update={
            "interests": _unique(interests),
            "travel_style": travel_style,
            "disliked_activities": _unique(disliked_activities),
            "food_preferences": _unique(food_preferences),
            "mobility_constraints": _unique(mobility_constraints),
            "transport_preference": transport_preference,
            "avoid_expensive_hotels": request.avoid_expensive_hotels
            or bool(proxy_context.get("avoid_expensive_hotels")),
            "avoid_tiring_activities": request.avoid_tiring_activities
            or bool(proxy_context.get("avoid_tiring_activities")),
        }
    )


def retrieve_destinations(
    request: PlanningRequest,
    data: dict[str, Any] | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Rank reference destinations with RAG evidence and travel constraints."""
    planning_data = data or load_planning_data()
    rag_scores = destination_rag_scores(request, planning_data)
    interest_set = {_normalized(interest) for interest in request.interests}
    ranked: list[tuple[float, dict[str, Any]]] = []
    for destination in planning_data["destinations"]:
        destination_interests = {_normalized(interest) for interest in destination["interests"]}
        score = (10 * len(interest_set & destination_interests)) + rag_scores.get(
            destination["name"], 0.0
        )
        if _normalized(destination["name"]) == _normalized(request.starting_point):
            score -= 2
        if request.avoid_tiring_activities:
            has_easy_activity = any(
                option["intensity"] == "low" for option in destination["activity_options"]
            )
            score += 2 if has_easy_activity else -4
        if request.avoid_expensive_hotels:
            score += 2 if destination["accommodation_lkr"]["budget"] <= 6500 else -2
        ranked.append((score, destination))

    return [
        destination
        for score, destination in sorted(
            ranked, key=lambda item: (-item[0], item[1]["name"])
        )[:limit]
        if score > 0
    ]


def _fit_route_to_days(base_route: list[str], trip_days: int, starting_point: str) -> list[str]:
    """Trim or repeat a route template to match the requested trip length."""
    route = list(base_route)
    if len(route) >= trip_days:
        return route[:trip_days]
    while len(route) < trip_days:
        if _normalized(route[-1]) == _normalized(starting_point) and len(route) > 1:
            route.insert(-1, route[-2])
        else:
            route.append(route[-1])
    return route


def select_daily_route(
    request: PlanningRequest,
    retrieved_destinations: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Select a geographically ordered daily route for the request."""
    interests = {_normalized(interest) for interest in request.interests}
    low_budget = "budget" in _normalized(request.travel_style) or request.avoid_expensive_hotels

    if low_budget and request.trip_days <= 4:
        return _fit_route_to_days(["Galle", "Mirissa", request.starting_point], request.trip_days, request.starting_point)
    if {"beaches", "wildlife"} <= interests:
        return _fit_route_to_days(
            ["Galle", "Mirissa", "Tissamaharama", "Mirissa", request.starting_point],
            request.trip_days,
            request.starting_point,
        )
    if {"culture", "tea estates", "scenic trains", "beaches"} <= interests:
        return _fit_route_to_days(
            ["Kandy", "Kandy", "Nuwara Eliya", "Ella", "Ella", "Tangalle", "Galle"],
            request.trip_days,
            request.starting_point,
        )

    destinations = retrieved_destinations or retrieve_destinations(request)
    route = [destination["name"] for destination in destinations[: max(1, min(3, request.trip_days))]]
    if not route:
        route = [request.starting_point]
    return _fit_route_to_days(route, request.trip_days, request.starting_point)


def _route_lookup(data: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    """Index stored routes in both directions by normalized endpoints."""
    routes: dict[tuple[str, str], dict[str, Any]] = {}
    for route in data["routes"]:
        origin = _normalized(route["origin"])
        destination = _normalized(route["destination"])
        routes[(origin, destination)] = route
        reverse = dict(route)
        reverse["origin"], reverse["destination"] = route["destination"], route["origin"]
        routes.setdefault((destination, origin), reverse)
    return routes


def estimate_route_leg(
    day_number: int,
    origin: str,
    destination: str,
    request: PlanningRequest,
    data: dict[str, Any] | None = None,
) -> RouteLeg:
    """Create one deterministic route leg using reference distance and fare data."""
    if _normalized(origin) == _normalized(destination):
        return RouteLeg(
            day_number=day_number,
            origin=origin,
            destination=destination,
            transport_mode="local transfer",
            distance_km=Decimal("0.00"),
            travel_hours=Decimal("0.00"),
            estimated_cost=Decimal("0.00"),
            currency=request.currency,
            time_feasible=True,
            notes=["No inter-city transfer planned."],
        )

    data = data or load_planning_data()
    route = _route_lookup(data).get((_normalized(origin), _normalized(destination)))
    if route is None:
        return RouteLeg(
            day_number=day_number,
            origin=origin,
            destination=destination,
            transport_mode="route research required",
            distance_km=Decimal("0.00"),
            travel_hours=Decimal("8.00"),
            estimated_cost=Decimal("0.00"),
            currency=request.currency,
            time_feasible=False,
            notes=["No reference route entry exists; map API lookup is required later."],
        )

    wants_train = "scenic trains" in {_normalized(interest) for interest in request.interests}
    transport_preference = _normalized(request.transport_preference or "")
    if wants_train and "train_hours" in route:
        mode = "train"
        hours = route["train_hours"]
        cost = route["train_cost_lkr"]
    elif "public" in transport_preference:
        mode = "public transport"
        hours = route["public_hours"]
        cost = route["public_cost_lkr"]
    else:
        mode = "private car"
        hours = route["road_hours"]
        cost = route["private_cost_lkr"]

    max_hours = Decimal("4.50") if request.avoid_tiring_activities else Decimal("6.00")
    travel_hours = _money(hours)
    return RouteLeg(
        day_number=day_number,
        origin=origin,
        destination=destination,
        transport_mode=mode,
        distance_km=_money(route["distance_km"]),
        travel_hours=travel_hours,
        estimated_cost=_money(cost),
        currency=request.currency,
        time_feasible=travel_hours <= max_hours,
        notes=[] if travel_hours <= max_hours else [f"Transfer exceeds {max_hours} hours."],
    )


def build_route_legs(
    request: PlanningRequest,
    daily_route: list[str],
    data: dict[str, Any] | None = None,
) -> list[RouteLeg]:
    """Build consecutive route legs for every day in a selected route."""
    legs: list[RouteLeg] = []
    origin = request.starting_point
    for day_number, destination in enumerate(daily_route, start=1):
        leg = estimate_route_leg(day_number, origin, destination, request, data=data)
        legs.append(leg)
        origin = destination
    return legs


def check_itinerary_feasibility(
    route_legs: list[RouteLeg],
    avoid_tiring_activities: bool = False,
) -> list[str]:
    """Return timing and transfer warnings for a draft itinerary."""
    max_hours = Decimal("4.50") if avoid_tiring_activities else Decimal("6.00")
    warnings: list[str] = []
    daily_hours: defaultdict[int, Decimal] = defaultdict(lambda: Decimal("0.00"))
    daily_leg_counts: defaultdict[int, int] = defaultdict(int)

    for leg in route_legs:
        daily_hours[leg.day_number] += leg.travel_hours
        daily_leg_counts[leg.day_number] += 1
        if not leg.time_feasible:
            warnings.append(
                f"Day {leg.day_number}: {leg.origin} to {leg.destination} is too long for this travel style."
            )

    for day_number, hours in sorted(daily_hours.items()):
        if hours > max_hours:
            warnings.append(f"Day {day_number}: total transfer time is {hours} hours.")
        if daily_leg_counts[day_number] > 1 and hours > Decimal("4.00"):
            warnings.append(
                f"Day {day_number}: multiple inter-city transfers make the route unrealistic."
            )

    return _unique(warnings)


def _destination_map(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index reference destinations by normalized name."""
    return {_normalized(destination["name"]): destination for destination in data["destinations"]}


def _cost_profile(request: PlanningRequest, data: dict[str, Any]) -> dict[str, Any]:
    """Select the applicable daily cost profile for the travel style."""
    style = "budget" if request.avoid_expensive_hotels else _normalized(request.travel_style)
    if style not in data["cost_profiles"]:
        style = "balanced"
    return data["cost_profiles"][style]


def _accommodation_style(request: PlanningRequest, destination: dict[str, Any]) -> str:
    """Select an accommodation tier without booking a property."""
    if request.avoid_expensive_hotels or "budget" in _normalized(request.travel_style):
        return "budget"
    if "comfortable" in _normalized(request.travel_style):
        return "comfortable"
    if "balanced" in destination["accommodation_lkr"]:
        return "balanced"
    return "budget"


def _select_activities(
    destination: dict[str, Any],
    request: PlanningRequest,
    travel_hours: Decimal,
) -> list[dict[str, Any]]:
    """Choose interest-matched activities that fit travel intensity constraints."""
    interest_set = {_normalized(interest) for interest in request.interests}
    disliked = " ".join(request.disliked_activities).lower()
    candidates: list[dict[str, Any]] = []
    for option in destination["activity_options"]:
        option_interests = {_normalized(interest) for interest in option["interests"]}
        if request.avoid_tiring_activities and option["intensity"] != "low":
            continue
        if any(disliked_word and disliked_word in option["description"].lower() for disliked_word in disliked.split(",")):
            continue
        if interest_set & option_interests:
            candidates.append(option)

    if not candidates:
        candidates = [
            option
            for option in destination["activity_options"]
            if not request.avoid_tiring_activities or option["intensity"] == "low"
        ]
    if not candidates:
        candidates = destination["activity_options"][:1]

    max_activities = 1 if travel_hours >= Decimal("3.50") else 2
    return candidates[:max_activities]


def schedule_itinerary(
    request: PlanningRequest,
    daily_route: list[str],
    route_legs: list[RouteLeg],
    data: dict[str, Any] | None = None,
) -> tuple[list[ItineraryDraft], dict[str, Decimal]]:
    """Create itinerary days and authoritative categorized cost totals."""
    data = data or load_planning_data()
    destinations = _destination_map(data)
    cost_profile = _cost_profile(request, data)
    food_per_day = _money(cost_profile["food_per_day_lkr"])
    cost_breakdown = {
        "accommodation": Decimal("0.00"),
        "transport": Decimal("0.00"),
        "food": Decimal("0.00"),
        "activities": Decimal("0.00"),
    }
    itinerary: list[ItineraryDraft] = []

    for index, city in enumerate(daily_route):
        day_number = index + 1
        destination = destinations[_normalized(city)]
        leg = route_legs[index]
        activities = _select_activities(destination, request, leg.travel_hours)
        activity_cost = _money(sum(Decimal(str(item["cost_lkr"])) for item in activities))
        is_final_return_home = (
            day_number == len(daily_route)
            and _normalized(city) == _normalized(request.starting_point)
        )
        accommodation_style = _accommodation_style(request, destination)
        accommodation_cost = (
            Decimal("0.00")
            if is_final_return_home
            else _money(destination["accommodation_lkr"][accommodation_style])
        )

        cost_breakdown["transport"] += leg.estimated_cost
        cost_breakdown["food"] += food_per_day
        cost_breakdown["activities"] += activity_cost
        cost_breakdown["accommodation"] += accommodation_cost

        risk_notes = list(leg.notes)
        if leg.travel_hours >= Decimal("3.50"):
            risk_notes.append("Keep the activity block light after the transfer.")

        itinerary.append(
            ItineraryDraft(
                day_number=day_number,
                city=city,
                activities=[activity["description"] for activity in activities],
                transport=[
                    f"{leg.origin} to {leg.destination} by {leg.transport_mode} ({leg.travel_hours}h)"
                ],
                hotel_area=None if is_final_return_home else destination["hotel_area"],
                meal_suggestions=_unique(
                    destination["meal_suggestions"] + request.food_preferences
                )[:3],
                estimated_cost=_money(
                    leg.estimated_cost + food_per_day + activity_cost + accommodation_cost
                ),
                currency=request.currency,
                time_feasible=leg.time_feasible,
                risk_notes=_unique(risk_notes),
            )
        )

    return itinerary, {key: _money(value) for key, value in cost_breakdown.items()}


def build_budget_scenario(
    request: PlanningRequest,
    cost_breakdown: dict[str, Decimal],
) -> BudgetScenario:
    """Convert itinerary costs into the Budget Guardian input contract."""
    return BudgetScenario(
        total_budget=request.budget,
        already_spent=Decimal("0.00"),
        proposed_costs=cost_breakdown,
        emergency_reserve=_money(request.budget * Decimal("0.10")),
        currency=request.currency,
        days_left=request.trip_days,
    )


def _build_once(
    request: PlanningRequest,
    data: dict[str, Any],
    budget_runner: BudgetRunner,
) -> PlanningAgentResponse:
    """Build and budget-validate one personalized itinerary draft."""
    proxy_context = read_user_context(request.user_id, data) if request.user_id else {}
    profile = read_profile(request.user_id, data) if request.user_id else None
    personalized = merge_preference_memory(request, profile, proxy_context)
    destinations = retrieve_destinations(personalized, data)
    daily_route = select_daily_route(personalized, destinations)
    route_legs = build_route_legs(personalized, daily_route, data)
    draft_itinerary, cost_breakdown = schedule_itinerary(
        personalized, daily_route, route_legs, data
    )
    budget_response = budget_runner(build_budget_scenario(personalized, cost_breakdown))
    feasibility_warnings = check_itinerary_feasibility(
        route_legs, personalized.avoid_tiring_activities
    )
    if budget_response.decision.status != BudgetStatus.WITHIN_BUDGET:
        feasibility_warnings.append(
            f"Budget status is {budget_response.decision.status.value}; keep this as a draft."
        )

    personalization_notes = [
        f"Matched interests: {', '.join(personalized.interests)}.",
        f"Travel style: {personalized.travel_style}; transport: {personalized.transport_preference}.",
    ]
    if proxy_context:
        personalization_notes.append("Consented user context was checked before preference merging.")
    if profile:
        personalization_notes.append("Profile DB preferences were merged with the request.")

    return PlanningAgentResponse(
        request_summary=(
            f"{personalized.trip_days}-day draft from {personalized.starting_point} for "
            f"{personalized.traveller_type.value} traveller, budget {personalized.currency} {personalized.budget}."
        ),
        draft_itinerary=draft_itinerary,
        route_legs=route_legs,
        personalization_notes=personalization_notes,
        feasibility_warnings=_unique(feasibility_warnings),
        budget_decision=budget_response.decision,
        budget_explanation=budget_response.explanation,
        budget_recommended_actions=budget_response.recommended_actions,
        is_final_confirmation=False,
    )


def build_planning_response(
    request: PlanningRequest,
    budget_runner: BudgetRunner,
    data_path: Path | None = None,
) -> PlanningAgentResponse:
    """Build a draft itinerary and validate it through the supplied Budget Guardian."""
    data = load_planning_data(data_path)
    response = _build_once(request, data, budget_runner)

    if response.budget_decision.status == BudgetStatus.OVER_BUDGET and (
        request.travel_style != "budget"
        or request.transport_preference != "public transport"
        or not request.avoid_expensive_hotels
    ):
        cheaper_request = request.model_copy(
            update={
                "travel_style": "budget",
                "transport_preference": "public transport",
                "avoid_expensive_hotels": True,
            }
        )
        cheaper_response = _build_once(cheaper_request, data, budget_runner)
        cheaper_response.personalization_notes.append(
            "The draft was revised once to budget lodging and public transport after budget validation."
        )
        return cheaper_response

    return response
