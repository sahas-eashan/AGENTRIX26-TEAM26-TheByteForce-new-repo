"""Deterministic route distance and transport cost evaluation."""

from __future__ import annotations

import heapq
import json
import os
import re
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from tourist_companion_ai.schemas import (
    DistanceDataSource,
    DistanceCostRequest,
    DistanceCostResponse,
    FareBreakdown,
    NearbyLocation,
    RouteOptimization,
    RouteSegment,
    TransportMode,
    TransportOption,
)

MONEY = Decimal("0.01")
DEFAULT_DATA_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "distance_cost_mock_data.json"
)
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
OSRM_ROUTE_URL_TEMPLATE = (
    "https://router.project-osrm.org/route/v1/driving/"
    "{origin_lon},{origin_lat};{destination_lon},{destination_lat}"
)
LIVE_PROVIDER_TIMEOUT_SECONDS = 15

PUBLIC_MODES = {TransportMode.PUBLIC_TRANSPORT, TransportMode.TRAIN, TransportMode.BUS}
PRIVATE_MODES = {TransportMode.TAXI, TransportMode.TUK_TUK, TransportMode.PRIVATE_CAR}


def _money(value: Decimal | int | float | str) -> Decimal:
    """Normalize a value to two decimal places using commercial rounding."""
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def _normalized(value: str) -> str:
    """Normalize free text for case-insensitive dataset matching."""
    return re.sub(r"\s+", " ", value.strip().lower())


def _mode(value: str | TransportMode) -> TransportMode:
    """Convert a stored mode string into the shared transport enum."""
    if isinstance(value, TransportMode):
        return value
    return TransportMode(value)


def _unique(values: list[str]) -> list[str]:
    """Deduplicate non-empty strings while preserving their input order."""
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = value.strip()
        key = _normalized(cleaned)
        if cleaned and key not in seen:
            result.append(cleaned)
            seen.add(key)
    return result


def _unique_vehicle_ids(values: list[str]) -> list[str]:
    """Deduplicate vehicle identifiers while preserving input order."""
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value not in seen:
            result.append(value)
            seen.add(value)
    return result


@lru_cache(maxsize=1)
def _load_default_data() -> dict[str, Any]:
    """Load and cache the bundled distance and fare reference dataset."""
    return json.loads(DEFAULT_DATA_PATH.read_text(encoding="utf-8-sig"))


def load_distance_cost_data(path: Path | None = None) -> dict[str, Any]:
    """Load distance and fare reference data from the default or explicit path."""
    if path is None:
        return _load_default_data()
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _live_user_agent() -> str:
    """Return the explicit User-Agent required by Nominatim usage policy."""
    user_agent = os.getenv("OSM_USER_AGENT", "").strip()
    if not user_agent:
        raise RuntimeError("OSM_USER_AGENT is required for live Nominatim/OSRM distance mode")
    return user_agent


def _http_get_json(
    client: httpx.Client,
    url: str,
    *,
    params: dict[str, Any],
    headers: dict[str, str],
) -> Any:
    response = client.get(url, params=params, headers=headers)
    response.raise_for_status()
    return response.json()


def geocode_live_location(
    location: str,
    *,
    client: httpx.Client | None = None,
    user_agent: str | None = None,
) -> dict[str, Decimal | str]:
    """Resolve a Sri Lanka location through live Nominatim geocoding."""
    user_agent = user_agent or _live_user_agent()
    owns_client = client is None
    client = client or httpx.Client(timeout=LIVE_PROVIDER_TIMEOUT_SECONDS)
    try:
        payload = _http_get_json(
            client,
            NOMINATIM_SEARCH_URL,
            params={
                "q": f"{location}, Sri Lanka",
                "format": "json",
                "limit": 1,
                "countrycodes": "lk",
            },
            headers={"User-Agent": user_agent},
        )
    finally:
        if owns_client:
            client.close()

    if not isinstance(payload, list) or not payload:
        raise ValueError(f"Nominatim returned no Sri Lanka result for location: {location}")
    result = payload[0]
    try:
        return {
            "name": str(result.get("display_name") or location),
            "lat": Decimal(str(result["lat"])),
            "lon": Decimal(str(result["lon"])),
        }
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Nominatim response missing coordinates for location: {location}") from exc


def fetch_live_osrm_route(
    origin: dict[str, Decimal | str],
    destination: dict[str, Decimal | str],
    *,
    client: httpx.Client | None = None,
    user_agent: str | None = None,
) -> dict[str, Decimal]:
    """Fetch live OSRM driving distance and duration."""
    user_agent = user_agent or _live_user_agent()
    owns_client = client is None
    client = client or httpx.Client(timeout=LIVE_PROVIDER_TIMEOUT_SECONDS)
    url = OSRM_ROUTE_URL_TEMPLATE.format(
        origin_lon=origin["lon"],
        origin_lat=origin["lat"],
        destination_lon=destination["lon"],
        destination_lat=destination["lat"],
    )
    try:
        payload = _http_get_json(
            client,
            url,
            params={
                "overview": "false",
                "alternatives": "false",
                "steps": "false",
            },
            headers={"User-Agent": user_agent},
        )
    finally:
        if owns_client:
            client.close()

    if not isinstance(payload, dict) or payload.get("code") != "Ok":
        raise ValueError(f"OSRM route request failed: {payload!r}")
    routes = payload.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("OSRM returned no driving route")
    route = routes[0]
    try:
        return {
            "distance_km": _money(Decimal(str(route["distance"])) / Decimal("1000")),
            "duration_minutes": _money(Decimal(str(route["duration"])) / Decimal("60")),
        }
    except (KeyError, TypeError) as exc:
        raise ValueError("OSRM response missing distance or duration") from exc


def evaluate_live_distance_cost(
    request: DistanceCostRequest,
    *,
    client: httpx.Client | None = None,
) -> DistanceCostResponse:
    """Evaluate live map route and private ride fare using Nominatim + OSRM."""
    if request.destination is None:
        raise ValueError("live provider distance mode requires a destination")
    if request.candidate_destinations or request.interests:
        raise ValueError("live provider distance mode does not support nearest-location search")
    if request.transport_preference in PUBLIC_MODES or request.transport_preference == TransportMode.MIXED:
        raise ValueError(
            "live provider distance mode only supports private driving routes; "
            "the referenced APIs do not provide public timetable or traffic data"
        )

    data = load_distance_cost_data()
    mode = request.transport_preference or TransportMode.TAXI
    if mode not in PRIVATE_MODES:
        raise ValueError(f"live provider distance mode does not support mode: {mode.value}")

    user_agent = _live_user_agent()
    owns_client = client is None
    client = client or httpx.Client(timeout=LIVE_PROVIDER_TIMEOUT_SECONDS)
    try:
        origin = geocode_live_location(request.origin, client=client, user_agent=user_agent)
        destination = geocode_live_location(
            request.destination,
            client=client,
            user_agent=user_agent,
        )
        route = fetch_live_osrm_route(origin, destination, client=client, user_agent=user_agent)
    finally:
        if owns_client:
            client.close()

    distance = route["distance_km"]
    duration_minutes = route["duration_minutes"]
    duration_hours = _money(duration_minutes / Decimal("60"))
    vehicle_type = _select_vehicle_type(request, mode, data)
    fare_breakdown = estimate_ride_fare(
        distance_km=distance,
        duration_minutes=duration_minutes,
        vehicle_type=vehicle_type,
        surge_multiplier=request.surge_multiplier,
        currency=request.currency,
        data=data,
    )

    warnings: list[str] = []
    if request.max_budget is not None and fare_breakdown.final_total > request.max_budget:
        warnings.append(f"Estimated cost exceeds max budget {request.currency} {request.max_budget}.")
    if request.max_travel_hours is not None and duration_hours > request.max_travel_hours:
        warnings.append(f"Travel time exceeds max limit {request.max_travel_hours} hours.")
    if request.avoid_tiring_route and duration_hours > Decimal("4.50"):
        warnings.append("Route is likely tiring for the user's preference.")

    segment = RouteSegment(
        origin=request.origin,
        destination=request.destination,
        transport_mode=mode,
        distance_km=distance,
        travel_hours=duration_hours,
        estimated_cost=fare_breakdown.final_total,
        currency=request.currency,
        service_notes=[
            "Live Nominatim geocoding.",
            "Live OSRM driving route distance and duration.",
            "Fare is an estimate, not a confirmed provider quote or booking.",
            "No public timetable or traffic API is supplied by the referenced Ride Booking Agent repo.",
        ],
        fare_breakdown=fare_breakdown,
    )
    option = TransportOption(
        label="Live OSRM private driving route",
        route_summary=(
            f"{request.origin} -> {request.destination} by {mode.value} "
            f"({vehicle_type})"
        ),
        path=[request.origin, request.destination],
        segments=[segment],
        total_distance_km=distance,
        total_travel_hours=duration_hours,
        total_estimated_cost=fare_breakdown.final_total,
        currency=request.currency,
        comfort_level="high" if mode in {TransportMode.TAXI, TransportMode.PRIVATE_CAR} else "medium",
        selected_vehicle_type=vehicle_type,
        available_vehicle_ids=[],
        recommended_for=_recommendation_tags(
            "Live OSRM private driving route",
            [mode.value],
            request,
        ),
        constraints_or_warnings=_unique(warnings),
        feasible=not warnings,
    )

    return DistanceCostResponse(
        request_summary=_request_summary(request),
        nearby_locations=[],
        transport_options=[option],
        recommended_option=0,
        explanation=(
            f"Live provider route from {request.origin} to {request.destination}: "
            f"{distance} km, {duration_hours} h, estimated fare "
            f"{request.currency} {fare_breakdown.final_total}."
        ),
        warnings=[],
        data_source="live_nominatim_osrm",
    )


def _locations(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Index reference locations by their normalized names."""
    return {_normalized(location["name"]): location for location in data["locations"]}


def _graph(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Build a bidirectional adjacency list from stored route edges."""
    graph: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in data["edges"]:
        for option in edge["options"]:
            forward = dict(option)
            forward["origin"] = edge["origin"]
            forward["destination"] = edge["destination"]
            graph[_normalized(edge["origin"])].append(forward)

            reverse = dict(option)
            reverse["origin"] = edge["destination"]
            reverse["destination"] = edge["origin"]
            graph[_normalized(edge["destination"])].append(reverse)
    return graph


def _allowed_modes(request: DistanceCostRequest) -> set[TransportMode]:
    """Resolve the transport modes permitted by a structured request."""
    if request.transport_preference is None or request.transport_preference == TransportMode.MIXED:
        return PUBLIC_MODES | PRIVATE_MODES
    if request.transport_preference == TransportMode.PUBLIC_TRANSPORT:
        return PUBLIC_MODES
    return {request.transport_preference}


def _select_vehicle_type(
    request: DistanceCostRequest,
    mode: TransportMode,
    data: dict[str, Any],
) -> str:
    """Select the vehicle class that satisfies capacity and preference rules."""
    profiles = data.get("vehicle_pricing_profiles", {})
    if request.preferred_vehicle_type:
        preferred = _normalized(request.preferred_vehicle_type).replace(" ", "_")
        if preferred in profiles:
            return preferred

    required = {_normalized(feature).replace(" ", "_") for feature in request.required_features}
    if "wheelchair_accessible" in required:
        return "accessible"
    if mode == TransportMode.TUK_TUK:
        return "tuk_tuk"
    if request.travellers >= 7:
        return "van"
    if request.travellers >= 5:
        return "suv"
    if request.luggage and request.travellers >= 4:
        return "suv"
    if request.max_budget is not None and request.max_budget <= Decimal("10000"):
        return "economy"
    if mode == TransportMode.PRIVATE_CAR:
        return "sedan"
    return "standard"


def _matching_vehicle_ids(
    request: DistanceCostRequest,
    vehicle_type: str,
    data: dict[str, Any],
) -> list[str]:
    """Find available reference vehicles satisfying capacity and feature needs."""
    required = {_normalized(feature).replace(" ", "_") for feature in request.required_features}
    if request.luggage:
        required.add("luggage_space")
    matching: list[str] = []
    for vehicle in data.get("vehicle_fleet", []):
        if vehicle.get("status") != "available":
            continue
        if vehicle.get("capacity", 0) < request.travellers:
            continue
        features = {_normalized(feature).replace(" ", "_") for feature in vehicle.get("features", [])}
        if not required <= features:
            if "luggage_space" in required and "large_luggage_space" in features:
                missing = required - features - {"luggage_space"}
                if missing:
                    continue
            else:
                continue
        if vehicle.get("type") == vehicle_type:
            matching.append(vehicle["id"])
    if matching:
        return matching

    for vehicle in data.get("vehicle_fleet", []):
        if (
            vehicle.get("status") == "available"
            and vehicle.get("capacity", 0) >= request.travellers
        ):
            features = {
                _normalized(feature).replace(" ", "_")
                for feature in vehicle.get("features", [])
            }
            if required <= features or (
                "luggage_space" in required
                and "large_luggage_space" in features
                and not (required - features - {"luggage_space"})
            ):
                matching.append(vehicle["id"])
    return matching


def estimate_ride_fare(
    distance_km: Decimal | int | float | str,
    duration_minutes: Decimal | int | float | str,
    vehicle_type: str,
    surge_multiplier: Decimal | int | float | str = Decimal("1.00"),
    currency: str = "LKR",
    data: dict[str, Any] | None = None,
) -> FareBreakdown:
    """Calculate a ride fare from distance, duration, vehicle class, and surge."""
    data = data or load_distance_cost_data()
    profiles = data.get("vehicle_pricing_profiles", {})
    vehicle_key = _normalized(vehicle_type).replace(" ", "_")
    if vehicle_key not in profiles:
        raise ValueError(f"unknown vehicle type: {vehicle_type}")

    profile = profiles[vehicle_key]
    base_fare = _money(profile["base_fare_lkr"])
    distance_charge = _money(_money(distance_km) * _money(profile["per_km_lkr"]))
    time_charge = _money(_money(duration_minutes) * _money(profile["per_minute_lkr"]))
    subtotal = _money(
        (base_fare + distance_charge + time_charge)
        * _money(profile.get("class_multiplier", 1))
    )
    surge = _money(surge_multiplier)
    final_total = _money(subtotal * surge)
    return FareBreakdown(
        vehicle_type=vehicle_key,
        base_fare=base_fare,
        distance_charge=distance_charge,
        time_charge=time_charge,
        subtotal=subtotal,
        surge_multiplier=surge,
        final_total=final_total,
        currency=currency,
    )


def _edge_score(option: dict[str, Any], optimization: RouteOptimization) -> float:
    """Calculate the non-negative route-search weight for one edge."""
    distance = float(option["distance_km"])
    hours = float(option["travel_hours"])
    cost = float(option["cost_lkr"])
    comfort_penalty = max(0, 5 - int(option.get("comfort", 3)))

    if optimization == RouteOptimization.SHORTEST_DISTANCE:
        return distance
    if optimization == RouteOptimization.FASTEST:
        return hours
    if optimization == RouteOptimization.LOWEST_COST:
        return cost
    return hours * 1200 + cost * 0.65 + distance * 30 + comfort_penalty * 350


def _path_to_option(
    label: str,
    path_edges: list[dict[str, Any]],
    request: DistanceCostRequest,
    data: dict[str, Any],
) -> TransportOption:
    """Convert route edges into an authoritative transport option contract."""
    segments: list[RouteSegment] = []
    total_distance = Decimal("0.00")
    total_hours = Decimal("0.00")
    total_cost = Decimal("0.00")
    comfort_scores: list[int] = []
    warnings: list[str] = []
    vehicle_ids: list[str] = []
    selected_vehicle_types: list[str] = []

    for option in path_edges:
        mode = _mode(option["mode"])
        distance = _money(option["distance_km"])
        hours = _money(option["travel_hours"])
        fare_breakdown: FareBreakdown | None = None
        if mode in PRIVATE_MODES:
            vehicle_type = _select_vehicle_type(request, mode, data)
            selected_vehicle_types.append(vehicle_type)
            fare_breakdown = estimate_ride_fare(
                distance_km=distance,
                duration_minutes=hours * Decimal("60"),
                vehicle_type=vehicle_type,
                surge_multiplier=request.surge_multiplier,
                currency=request.currency,
                data=data,
            )
            cost = fare_breakdown.final_total
            matching = _matching_vehicle_ids(request, vehicle_type, data)
            vehicle_ids.extend(matching)
            if not matching:
                warnings.append(
                    f"No available reference vehicle matches {vehicle_type} with requested capacity/features."
                )
        else:
            cost = _money(option["cost_lkr"])
        total_distance += distance
        total_hours += hours
        total_cost += cost
        comfort_scores.append(int(option.get("comfort", 3)))
        segments.append(
            RouteSegment(
                origin=option["origin"],
                destination=option["destination"],
                transport_mode=mode,
                distance_km=distance,
                travel_hours=hours,
                estimated_cost=cost,
                currency=request.currency,
                service_notes=option.get("notes", []),
                fare_breakdown=fare_breakdown,
            )
        )

    if request.max_budget is not None and total_cost > request.max_budget:
        warnings.append(f"Estimated cost exceeds max budget {request.currency} {request.max_budget}.")
    if request.max_travel_hours is not None and total_hours > request.max_travel_hours:
        warnings.append(f"Travel time exceeds max limit {request.max_travel_hours} hours.")
    if request.avoid_tiring_route and total_hours > Decimal("4.50"):
        warnings.append("Route is likely tiring for the user's preference.")
    if request.luggage and any(segment.transport_mode in PUBLIC_MODES for segment in segments):
        warnings.append("Public transport may be inconvenient with luggage.")

    comfort_average = sum(comfort_scores) / len(comfort_scores)
    comfort_level = (
        "high" if comfort_average >= 4 else "medium" if comfort_average >= 3 else "low"
    )
    path = [segments[0].origin] + [segment.destination for segment in segments]
    mode_names = _unique([segment.transport_mode.value for segment in segments])
    selected_vehicle_type = (
        _unique(selected_vehicle_types)[0] if selected_vehicle_types else None
    )
    recommended_for = _recommendation_tags(label, mode_names, request)

    return TransportOption(
        label=label,
        route_summary=(
            f"{' → '.join(path)} by {', '.join(mode_names)}"
            + (f" ({selected_vehicle_type})" if selected_vehicle_type else "")
        ),
        path=path,
        segments=segments,
        total_distance_km=_money(total_distance),
        total_travel_hours=_money(total_hours),
        total_estimated_cost=_money(total_cost),
        currency=request.currency,
        comfort_level=comfort_level,
        selected_vehicle_type=selected_vehicle_type,
        available_vehicle_ids=_unique_vehicle_ids(vehicle_ids),
        recommended_for=recommended_for,
        constraints_or_warnings=_unique(warnings),
        feasible=not warnings,
    )


def _recommendation_tags(
    label: str,
    mode_names: list[str],
    request: DistanceCostRequest,
) -> list[str]:
    """Generate evidence-based audience tags for a route option."""
    tags: list[str] = []
    if "public" in label.lower() or any(mode in {"bus", "train"} for mode in mode_names):
        tags.extend(["budget travellers", "low-cost transport"])
    if any(mode in {"taxi", "private_car", "tuk_tuk"} for mode in mode_names):
        tags.extend(["comfort", "luggage", "door-to-door travel"])
    if request.optimization == RouteOptimization.FASTEST:
        tags.append("time saving")
    if request.optimization == RouteOptimization.SHORTEST_DISTANCE:
        tags.append("shortest route")
    return _unique(tags)


def find_shortest_route(
    request: DistanceCostRequest,
    allowed_modes: set[TransportMode] | None = None,
    optimization: RouteOptimization | None = None,
    data: dict[str, Any] | None = None,
    label: str | None = None,
) -> TransportOption | None:
    """Find a weighted shortest route using non-negative edge weights."""
    data = data or load_distance_cost_data()
    if request.destination is None:
        raise ValueError("destination is required for route calculation")

    locations = _locations(data)
    origin_key = _normalized(request.origin)
    destination_key = _normalized(request.destination)
    if origin_key not in locations:
        raise ValueError(f"unknown origin: {request.origin}")
    if destination_key not in locations:
        raise ValueError(f"unknown destination: {request.destination}")
    if origin_key == destination_key:
        raise ValueError("origin and destination must be different locations")

    modes = allowed_modes or _allowed_modes(request)
    optimization = optimization or request.optimization
    graph = _graph(data)
    queue: list[tuple[float, str, list[dict[str, Any]]]] = [(0.0, origin_key, [])]
    best_scores: dict[str, float] = {origin_key: 0.0}

    while queue:
        current_score, node, path_edges = heapq.heappop(queue)
        if node == destination_key:
            return _path_to_option(
                label or _option_label(modes, optimization),
                path_edges,
                request,
                data,
            )
        if current_score > best_scores.get(node, float("inf")):
            continue

        for option in graph.get(node, []):
            mode = _mode(option["mode"])
            if mode not in modes:
                continue
            next_node = _normalized(option["destination"])
            next_score = current_score + _edge_score(option, optimization)
            if next_score < best_scores.get(next_node, float("inf")):
                best_scores[next_node] = next_score
                heapq.heappush(queue, (next_score, next_node, path_edges + [option]))

    return None


def _option_label(
    allowed_modes: set[TransportMode],
    optimization: RouteOptimization,
) -> str:
    """Build a human-readable label for a mode set and optimization goal."""
    if allowed_modes <= PUBLIC_MODES:
        prefix = "Public transport"
    elif allowed_modes <= PRIVATE_MODES:
        prefix = "Taxi/private"
    else:
        prefix = "Mixed transport"
    return f"{prefix} - {optimization.value.replace('_', ' ')}"


def compare_transport_options(
    request: DistanceCostRequest,
    data_path: Path | None = None,
) -> list[TransportOption]:
    """Build and rank distinct public, private, mixed, and shortest routes."""
    data = load_distance_cost_data(data_path)
    options: list[TransportOption] = []
    mode_sets = [
        ("Cheapest public transport", PUBLIC_MODES, RouteOptimization.LOWEST_COST),
        ("Fastest taxi/private", PRIVATE_MODES, RouteOptimization.FASTEST),
        ("Balanced mixed route", PUBLIC_MODES | PRIVATE_MODES, RouteOptimization.BALANCED),
        (
            "Shortest route",
            _allowed_modes(request),
            RouteOptimization.SHORTEST_DISTANCE,
        ),
    ]

    if request.transport_preference and request.transport_preference != TransportMode.MIXED:
        mode_sets.insert(
            0,
            (
                f"Requested {request.transport_preference.value}",
                _allowed_modes(request),
                request.optimization,
            ),
        )

    for label, modes, optimization in mode_sets:
        option = find_shortest_route(
            request,
            allowed_modes=modes,
            optimization=optimization,
            data=data,
            label=label,
        )
        if option and option.route_summary not in {item.route_summary for item in options}:
            options.append(option)

    return sorted(
        options,
        key=lambda option: (
            not option.feasible,
            option.total_estimated_cost if request.optimization == RouteOptimization.LOWEST_COST else Decimal("0"),
            option.total_travel_hours if request.optimization == RouteOptimization.FASTEST else Decimal("0"),
            option.total_distance_km if request.optimization == RouteOptimization.SHORTEST_DISTANCE else Decimal("0"),
            option.total_estimated_cost,
        ),
    )


def find_nearby_locations(
    request: DistanceCostRequest,
    limit: int = 3,
    data_path: Path | None = None,
) -> list[NearbyLocation]:
    """Find nearby destinations that match interests and route constraints."""
    data = load_distance_cost_data(data_path)
    origin_key = _normalized(request.origin)
    locations = _locations(data)
    if origin_key not in locations:
        raise ValueError(f"unknown origin: {request.origin}")

    interest_filter = {_normalized(value) for value in request.interests}
    candidates = request.candidate_destinations or [
        location["name"]
        for location in data["locations"]
        if _normalized(location["name"]) != origin_key
        and (
            not interest_filter
            or interest_filter
            & {_normalized(interest) for interest in location.get("interests", [])}
            or _normalized(location.get("category", "")) in interest_filter
        )
    ]

    nearby: list[NearbyLocation] = []
    for candidate in candidates:
        candidate_key = _normalized(candidate)
        if candidate_key not in locations or candidate_key == origin_key:
            continue
        candidate_request = request.model_copy(update={"destination": locations[candidate_key]["name"]})
        option = find_shortest_route(
            candidate_request,
            allowed_modes=_allowed_modes(request),
            optimization=RouteOptimization.SHORTEST_DISTANCE,
            data=data,
            label="Nearest feasible route",
        )
        if option is None:
            continue
        location = locations[candidate_key]
        nearby.append(
            NearbyLocation(
                name=location["name"],
                category=location["category"],
                interests=location.get("interests", []),
                best_option=option,
            )
        )

    return sorted(
        nearby,
        key=lambda item: (
            item.best_option.total_distance_km,
            item.best_option.total_travel_hours,
            item.best_option.total_estimated_cost,
            item.name,
        ),
    )[:limit]


def evaluate_distance_cost(
    request: DistanceCostRequest,
    data_path: Path | None = None,
    client: httpx.Client | None = None,
) -> DistanceCostResponse:
    """Produce the deterministic distance and reference-fare response."""
    if request.data_source == DistanceDataSource.LIVE_PROVIDER:
        if data_path is not None:
            raise ValueError("live provider distance mode does not accept data_path")
        return evaluate_live_distance_cost(request, client=client)

    data = load_distance_cost_data(data_path)
    warnings: list[str] = []
    options: list[TransportOption] = []
    nearby: list[NearbyLocation] = []

    if request.destination:
        options = compare_transport_options(request, data_path=data_path)
        if not options:
            warnings.append("No route found for the requested transport constraints.")

    if request.candidate_destinations or request.interests or not request.destination:
        nearby = find_nearby_locations(request, data_path=data_path)
        if not nearby:
            warnings.append("No nearby destinations matched the request.")

    recommended_index = _select_recommended_option(options, request)
    explanation = _build_explanation(options, nearby, recommended_index)
    known_locations = ", ".join(location["name"] for location in data["locations"])
    if _normalized(request.origin) not in _locations(data):
        warnings.append(f"Origin is outside the reference dataset. Known locations: {known_locations}.")

    return DistanceCostResponse(
        request_summary=_request_summary(request),
        nearby_locations=nearby,
        transport_options=options,
        recommended_option=recommended_index,
        explanation=explanation,
        warnings=_unique(warnings),
        data_source="reference_distance_cost_dataset",
    )


def _select_recommended_option(
    options: list[TransportOption],
    request: DistanceCostRequest,
) -> int | None:
    """Select the best feasible option index for the requested objective."""
    if not options:
        return None

    feasible_indexes = [index for index, option in enumerate(options) if option.feasible]
    candidate_indexes = feasible_indexes or list(range(len(options)))

    if request.optimization == RouteOptimization.LOWEST_COST:
        return min(candidate_indexes, key=lambda index: options[index].total_estimated_cost)
    if request.optimization == RouteOptimization.FASTEST:
        return min(candidate_indexes, key=lambda index: options[index].total_travel_hours)
    if request.optimization == RouteOptimization.SHORTEST_DISTANCE:
        return min(candidate_indexes, key=lambda index: options[index].total_distance_km)
    return min(
        candidate_indexes,
        key=lambda index: (
            options[index].total_estimated_cost / Decimal("1500")
            + options[index].total_travel_hours * Decimal("1.5")
            + options[index].total_distance_km / Decimal("80")
        ),
    )


def _build_explanation(
    options: list[TransportOption],
    nearby: list[NearbyLocation],
    recommended_index: int | None,
) -> str:
    """Summarize the deterministic route recommendation or nearest match."""
    if recommended_index is not None:
        option = options[recommended_index]
        return (
            f"Recommended {option.label}: {option.route_summary}, "
            f"{option.total_distance_km} km, {option.total_travel_hours} h, "
            f"{option.currency} {option.total_estimated_cost}."
        )
    if nearby:
        location = nearby[0]
        return (
            f"Nearest match is {location.name}: "
            f"{location.best_option.total_distance_km} km by "
            f"{location.best_option.route_summary}."
        )
    return "No feasible route or nearby location was found in the reference dataset."


def _request_summary(request: DistanceCostRequest) -> str:
    """Render a compact description of the structured route request."""
    destination = request.destination or "nearest matching location"
    preference = request.transport_preference.value if request.transport_preference else "any"
    return (
        f"Route from {request.origin} to {destination}; optimize for "
        f"{request.optimization.value}; transport preference {preference}; "
        f"travellers {request.travellers}."
    )
