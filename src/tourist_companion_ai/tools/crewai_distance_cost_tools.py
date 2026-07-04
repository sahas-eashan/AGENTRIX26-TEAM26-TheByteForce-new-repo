"""Decorator-defined CrewAI tools for route and transport-cost evaluation."""

import json
from decimal import Decimal

from crewai.tools import tool

from tourist_companion_ai.schemas import (
    DistanceCostRequest,
    RouteOptimization,
)
from tourist_companion_ai.tools.distance_cost_engine import (
    PRIVATE_MODES,
    PUBLIC_MODES,
    compare_transport_options,
    estimate_ride_fare,
    evaluate_distance_cost,
    evaluate_live_distance_cost,
    fetch_live_osrm_route,
    find_nearby_locations,
    find_shortest_route,
    geocode_live_location,
    load_distance_cost_data,
)


@tool("lookup_locations")
def location_lookup_tool(query: str | None = None) -> str:
    """List reference locations or match them by name, category, or interest."""
    locations = load_distance_cost_data()["locations"]
    if query:
        normalized_query = query.strip().lower()
        locations = [
            location
            for location in locations
            if normalized_query in location["name"].lower()
            or normalized_query in location["category"].lower()
            or any(normalized_query in interest.lower() for interest in location["interests"])
        ]
    return json.dumps(locations)


@tool("find_nearby_locations")
def nearby_location_tool(request: DistanceCostRequest, limit: int = 3) -> str:
    """Find the nearest matching destinations from an origin."""
    if not 1 <= limit <= 10:
        raise ValueError("limit must be between 1 and 10")
    nearby = find_nearby_locations(request, limit=limit)
    return "[" + ",".join(location.model_dump_json() for location in nearby) + "]"


@tool("optimize_route")
def route_optimization_tool(request: DistanceCostRequest) -> str:
    """Find the best route for the request's explicit optimization objective."""
    option = find_shortest_route(request)
    if option is None:
        raise ValueError("no route found for the requested optimization objective")
    return option.model_dump_json()


@tool("estimate_public_transport_cost")
def public_transport_cost_tool(
    request: DistanceCostRequest,
    optimization: RouteOptimization = RouteOptimization.LOWEST_COST,
) -> str:
    """Find a public train/bus route and its reference cost."""
    option = find_shortest_route(
        request,
        allowed_modes=PUBLIC_MODES,
        optimization=optimization,
        label=f"Public transport - {optimization.value.replace('_', ' ')}",
    )
    if option is None:
        raise ValueError("no public transport route found for the requested constraints")
    return option.model_dump_json()


@tool("estimate_taxi_fare")
def taxi_fare_estimate_tool(
    request: DistanceCostRequest,
    optimization: RouteOptimization = RouteOptimization.FASTEST,
) -> str:
    """Find a private/taxi/tuk-tuk route and its deterministic fare estimate."""
    option = find_shortest_route(
        request,
        allowed_modes=PRIVATE_MODES,
        optimization=optimization,
        label=f"Taxi/private - {optimization.value.replace('_', ' ')}",
    )
    if option is None:
        raise ValueError("no taxi/private route found for the requested constraints")
    return option.model_dump_json()


@tool("estimate_ride_fare")
def ride_fare_estimate_tool(
    distance_km: Decimal,
    duration_minutes: Decimal,
    vehicle_type: str,
    surge_multiplier: Decimal = Decimal("1.00"),
    currency: str = "LKR",
) -> str:
    """Calculate a ride fare from reference vehicle rules and explicit inputs."""
    if distance_km <= 0 or duration_minutes <= 0:
        raise ValueError("distance and duration must be positive")
    return estimate_ride_fare(
        distance_km=distance_km,
        duration_minutes=duration_minutes,
        vehicle_type=vehicle_type,
        surge_multiplier=surge_multiplier,
        currency=currency,
    ).model_dump_json()


@tool("compare_transport_options")
def transport_comparison_tool(request: DistanceCostRequest) -> str:
    """Compare public, private, mixed, and shortest route options."""
    options = compare_transport_options(request)
    return "[" + ",".join(option.model_dump_json() for option in options) + "]"


@tool("evaluate_distance_cost")
def distance_cost_evaluation_tool(request: DistanceCostRequest) -> str:
    """Produce the authoritative route, cost, recommendation, and warning evidence."""
    return evaluate_distance_cost(request).model_dump_json()


@tool("geocode_live_location")
def live_geocode_location_tool(location: str) -> str:
    """Resolve a Sri Lanka location through live Nominatim geocoding."""
    return json.dumps(geocode_live_location(location), default=str)


@tool("fetch_live_osrm_route")
def live_osrm_route_tool(origin: str, destination: str) -> str:
    """Resolve locations through Nominatim and fetch a live OSRM driving route."""
    origin_point = geocode_live_location(origin)
    destination_point = geocode_live_location(destination)
    return json.dumps(
        fetch_live_osrm_route(origin_point, destination_point),
        default=str,
    )


@tool("evaluate_live_distance_cost")
def live_distance_cost_evaluation_tool(request: DistanceCostRequest) -> str:
    """Evaluate live Nominatim/OSRM private driving route and fare estimate."""
    return evaluate_live_distance_cost(request).model_dump_json()
