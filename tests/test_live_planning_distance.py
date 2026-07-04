import os
from decimal import Decimal

import pytest
from dotenv import load_dotenv

from tourist_companion_ai.agents.distance_cost_agent import run_distance_cost_agent
from tourist_companion_ai.agents.planning_personalization import run_planning_agent
from tourist_companion_ai.schemas import (
    DistanceCostRequest,
    PlanningRequest,
    RouteOptimization,
)

load_dotenv()

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        os.getenv("RUN_LIVE_TESTS") != "1",
        reason="set RUN_LIVE_TESTS=1 to execute real CrewAI model calls",
    ),
]


def test_live_distance_cost_agent_preserves_reference_evidence() -> None:
    """Run the real distance crew while retaining deterministic route values."""
    request = DistanceCostRequest(
        origin="Kandy",
        destination="Nuwara Eliya",
        optimization=RouteOptimization.FASTEST,
        travellers=2,
    )
    response = run_distance_cost_agent(request)
    assert response.transport_options
    assert response.agent_explanation
    assert response.data_source == "reference_distance_cost_dataset"


def test_live_planning_agent_returns_draft_with_budget_validation() -> None:
    """Run Planning and Budget crews and require a non-final authoritative draft."""
    request = PlanningRequest(
        starting_point="Colombo",
        trip_days=3,
        budget=Decimal("150000.00"),
        currency="LKR",
        interests=["culture", "local food"],
    )
    response = run_planning_agent(request)
    assert response.draft_itinerary
    assert response.planning_explanation
    assert response.is_final_confirmation is False
