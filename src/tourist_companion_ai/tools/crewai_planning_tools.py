"""Decorator-defined CrewAI tools for deterministic planning operations."""

import json
from typing import Any

from crewai.tools import tool

from tourist_companion_ai.schemas import PlanningRequest, RouteLeg, TouristProfile
from tourist_companion_ai.tools.planning_engine import (
    build_route_legs,
    check_itinerary_feasibility,
    estimate_route_leg,
    merge_preference_memory,
    read_profile,
    read_user_context,
    retrieve_destinations,
    schedule_itinerary,
)


@tool("read_profile_db")
def read_profile_db_tool(user_id: str) -> str:
    """Read a tourist profile from the configured planning reference dataset."""
    profile = read_profile(user_id)
    return profile.model_dump_json() if profile else "{}"


@tool("read_user_context")
def read_user_context_tool(user_id: str) -> str:
    """Read consented personalization context from the planning reference dataset."""
    return json.dumps(read_user_context(user_id))


@tool("merge_preference_memory")
def preference_memory_tool(
    request: PlanningRequest,
    profile: TouristProfile | None = None,
    user_context: dict[str, Any] | None = None,
) -> str:
    """Merge explicit preferences with stored profile and consented context."""
    return merge_preference_memory(request, profile, user_context).model_dump_json()


@tool("retrieve_destinations")
def destination_rag_tool(request: PlanningRequest, limit: int = 8) -> str:
    """Retrieve and rank RAG-backed destinations by interests, style, budget, and intensity."""
    if not 1 <= limit <= 20:
        raise ValueError("limit must be between 1 and 20")
    return json.dumps(retrieve_destinations(request, limit=limit))


@tool("estimate_map_distance")
def map_distance_tool(
    origin: str,
    destination: str,
    request: PlanningRequest,
    day_number: int = 1,
) -> str:
    """Return authoritative reference distance, duration, mode, and route cost."""
    if day_number < 1:
        raise ValueError("day_number must be positive")
    return estimate_route_leg(day_number, origin, destination, request).model_dump_json()


@tool("check_itinerary_feasibility")
def itinerary_feasibility_tool(
    route_legs: list[RouteLeg],
    avoid_tiring_activities: bool = False,
) -> str:
    """Check route timing and flag unrealistic or tiring transfer days."""
    if not route_legs:
        raise ValueError("route_legs cannot be empty")
    warnings = check_itinerary_feasibility(route_legs, avoid_tiring_activities)
    return json.dumps({"time_feasible": not warnings, "warnings": warnings})


@tool("schedule_itinerary_time")
def time_scheduling_tool(request: PlanningRequest, daily_route: list[str]) -> str:
    """Build daily activity blocks and categorized costs for a selected route."""
    if not daily_route:
        raise ValueError("daily_route cannot be empty")
    route_legs = build_route_legs(request, daily_route)
    itinerary, cost_breakdown = schedule_itinerary(request, daily_route, route_legs)
    return json.dumps(
        {
            "draft_itinerary": [json.loads(day.model_dump_json()) for day in itinerary],
            "route_legs": [json.loads(leg.model_dump_json()) for leg in route_legs],
            "cost_breakdown": {
                category: str(amount) for category, amount in cost_breakdown.items()
            },
        }
    )
