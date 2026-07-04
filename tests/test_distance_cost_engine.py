from decimal import Decimal

import httpx
import pytest

from tourist_companion_ai.schemas import (
    DistanceDataSource,
    DistanceCostRequest,
    RouteOptimization,
    TransportMode,
)
from tourist_companion_ai.tools.distance_cost_engine import (
    compare_transport_options,
    estimate_ride_fare,
    evaluate_distance_cost,
    find_nearby_locations,
    find_shortest_route,
)


def test_public_transport_route_uses_train_or_bus_for_budget_request() -> None:
    request = DistanceCostRequest(
        origin="Colombo",
        destination="Ella",
        transport_preference=TransportMode.PUBLIC_TRANSPORT,
        optimization=RouteOptimization.LOWEST_COST,
        max_budget=Decimal("5000.00"),
    )

    option = find_shortest_route(request)

    assert option is not None
    assert option.path == ["Colombo", "Kandy", "Nuwara Eliya", "Ella"]
    assert {segment.transport_mode for segment in option.segments} <= {
        TransportMode.TRAIN,
        TransportMode.BUS,
    }
    assert option.total_estimated_cost <= Decimal("5000.00")


def test_same_location_route_is_rejected_without_division_by_zero() -> None:
    request = DistanceCostRequest(origin="Colombo", destination="Colombo")

    with pytest.raises(ValueError, match="must be different"):
        find_shortest_route(request)


def test_nearest_beach_from_galle_fort_is_unawatuna() -> None:
    request = DistanceCostRequest(
        origin="Galle Fort",
        interests=["beaches"],
        optimization=RouteOptimization.SHORTEST_DISTANCE,
    )

    nearby = find_nearby_locations(request)

    assert nearby[0].name == "Unawatuna"
    assert nearby[0].best_option.total_distance_km == Decimal("6.00")


def test_compare_transport_options_includes_public_and_taxi() -> None:
    request = DistanceCostRequest(
        origin="Galle Fort",
        destination="Mirissa",
        optimization=RouteOptimization.BALANCED,
        luggage=True,
    )

    options = compare_transport_options(request)

    labels = {option.label for option in options}
    assert "Cheapest public transport" in labels
    assert "Fastest taxi/private" in labels
    assert any(
        warning == "Public transport may be inconvenient with luggage."
        for option in options
        for warning in option.constraints_or_warnings
    )


def test_ride_fare_uses_vehicle_profile_formula() -> None:
    fare = estimate_ride_fare(
        distance_km=Decimal("10.00"),
        duration_minutes=Decimal("30.00"),
        vehicle_type="standard",
        surge_multiplier=Decimal("1.20"),
    )

    assert fare.base_fare == Decimal("250.00")
    assert fare.distance_charge == Decimal("1000.00")
    assert fare.time_charge == Decimal("600.00")
    assert fare.subtotal == Decimal("1850.00")
    assert fare.final_total == Decimal("2220.00")


def test_family_with_luggage_gets_suv_or_van_private_option() -> None:
    request = DistanceCostRequest(
        origin="Kandy",
        destination="Nuwara Eliya",
        travellers=5,
        luggage=True,
        transport_preference=TransportMode.TAXI,
        optimization=RouteOptimization.FASTEST,
    )

    option = find_shortest_route(request)

    assert option is not None
    assert option.selected_vehicle_type == "suv"
    assert option.available_vehicle_ids
    assert option.segments[0].fare_breakdown is not None
    assert option.total_estimated_cost == option.segments[0].fare_breakdown.final_total


def test_tiring_route_is_flagged_when_user_avoids_tiring_transfer() -> None:
    request = DistanceCostRequest(
        origin="Ella",
        destination="Mirissa",
        transport_preference=TransportMode.PUBLIC_TRANSPORT,
        avoid_tiring_route=True,
        max_travel_hours=Decimal("5.00"),
    )

    response = evaluate_distance_cost(request)

    assert response.transport_options
    assert response.transport_options[0].feasible is False
    assert any(
        "tiring" in warning or "Travel time exceeds" in warning
        for warning in response.transport_options[0].constraints_or_warnings
    )


def test_agent_response_recommends_indexed_option() -> None:
    request = DistanceCostRequest(
        origin="Kandy",
        destination="Nuwara Eliya",
        travellers=4,
        luggage=True,
        optimization=RouteOptimization.FASTEST,
    )

    response = evaluate_distance_cost(request)

    assert response.recommended_option is not None
    recommended = response.transport_options[response.recommended_option]
    assert recommended.total_travel_hours == min(
        option.total_travel_hours for option in response.transport_options if option.feasible
    )


def test_live_provider_uses_nominatim_and_osrm_without_reference_fallback(monkeypatch) -> None:
    monkeypatch.setenv("OSM_USER_AGENT", "tourist-companion-test/1.0")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search":
            query = request.url.params["q"]
            if query.startswith("Colombo"):
                return httpx.Response(
                    200,
                    json=[{"display_name": "Colombo, Sri Lanka", "lat": "6.9271", "lon": "79.8612"}],
                )
            if query.startswith("Ella"):
                return httpx.Response(
                    200,
                    json=[{"display_name": "Ella, Sri Lanka", "lat": "6.8667", "lon": "81.0466"}],
                )
        if request.url.path.startswith("/route/v1/driving/"):
            return httpx.Response(
                200,
                json={"code": "Ok", "routes": [{"distance": 12345.6, "duration": 3600.0}]},
            )
        return httpx.Response(404)

    request = DistanceCostRequest(
        origin="Colombo",
        destination="Ella",
        transport_preference=TransportMode.TAXI,
        data_source=DistanceDataSource.LIVE_PROVIDER,
    )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        response = evaluate_distance_cost(request, client=client)

    assert response.data_source == "live_nominatim_osrm"
    option = response.transport_options[0]
    assert option.total_distance_km == Decimal("12.35")
    assert option.total_travel_hours == Decimal("1.00")
    assert option.total_estimated_cost == Decimal("2685.00")
    assert "Live Nominatim geocoding." in option.segments[0].service_notes


def test_live_provider_requires_explicit_user_agent(monkeypatch) -> None:
    monkeypatch.delenv("OSM_USER_AGENT", raising=False)
    request = DistanceCostRequest(
        origin="Colombo",
        destination="Ella",
        transport_preference=TransportMode.TAXI,
        data_source=DistanceDataSource.LIVE_PROVIDER,
    )

    with pytest.raises(RuntimeError, match="OSM_USER_AGENT"):
        evaluate_distance_cost(request)


def test_live_provider_rejects_public_transport_without_timetable_fallback(monkeypatch) -> None:
    monkeypatch.setenv("OSM_USER_AGENT", "tourist-companion-test/1.0")
    request = DistanceCostRequest(
        origin="Colombo",
        destination="Ella",
        transport_preference=TransportMode.PUBLIC_TRANSPORT,
        data_source=DistanceDataSource.LIVE_PROVIDER,
    )

    with pytest.raises(ValueError, match="public timetable"):
        evaluate_distance_cost(request)
