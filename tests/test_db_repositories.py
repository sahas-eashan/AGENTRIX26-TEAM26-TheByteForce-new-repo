from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from tourist_companion_ai.db.repositories import UserDataRepository
from tourist_companion_ai.db.session_store import AuthSession, save_session
from tourist_companion_ai.schemas import UserFeedbackSignal
from tourist_companion_ai.tools.planning_engine import read_profile, read_user_context


def test_read_profile_falls_back_to_mock_when_db_unconfigured() -> None:
    profile = read_profile("demo-foreign-001")
    assert profile is not None
    assert profile.nationality == "British"


def test_read_user_context_falls_back_to_mock_when_db_unconfigured() -> None:
    context = read_user_context("demo-local-001")
    assert context["transport_preference"] == "public transport"


def test_repository_maps_profile_row() -> None:
    save_session(
        AuthSession(
            user_id="11111111-1111-1111-1111-111111111111",
            email="traveller@example.com",
            access_token="header.payload.signature",
            refresh_token="refresh-token-value",
        )
    )
    mock_client = MagicMock()
    mock_table = MagicMock()
    mock_client.table.return_value = mock_table
    mock_table.select.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.maybe_single.return_value = mock_table
    mock_table.execute.return_value = MagicMock(
        data={
            "id": "11111111-1111-1111-1111-111111111111",
            "nationality": "Sri Lankan",
            "traveller_type": "local",
            "budget": "75000.00",
            "currency": "LKR",
            "trip_days": 3,
            "interests": ["culture"],
            "travel_style": "budget",
            "disliked_activities": [],
            "food_preferences": ["vegetarian"],
            "mobility_constraints": [],
            "previous_feedback": [],
        }
    )

    with patch("tourist_companion_ai.db.repositories.get_authenticated_client", return_value=mock_client):
        profile = UserDataRepository().get_profile("11111111-1111-1111-1111-111111111111")

    assert profile is not None
    assert profile.budget == Decimal("75000.00")


def test_get_user_context_handles_missing_row() -> None:
    mock_client = MagicMock()
    mock_table = MagicMock()
    mock_client.table.return_value = mock_table
    mock_table.select.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.maybe_single.return_value = mock_table
    mock_table.execute.return_value = None

    with patch("tourist_companion_ai.db.repositories.get_authenticated_client", return_value=mock_client):
        context = UserDataRepository().get_user_context("11111111-1111-1111-1111-111111111111")

    assert context == {}


def test_repository_saves_feedback(monkeypatch) -> None:
    save_session(
        AuthSession(
            user_id="11111111-1111-1111-1111-111111111111",
            email="traveller@example.com",
            access_token="access",
            refresh_token="refresh",
        )
    )
    mock_client = MagicMock()
    mock_table = MagicMock()
    mock_client.table.return_value = mock_table
    mock_table.insert.return_value = mock_table
    mock_table.upsert.return_value = mock_table
    mock_table.select.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.maybe_single.return_value = mock_table
    mock_table.execute.return_value = MagicMock(data=None)

    feedback = UserFeedbackSignal(
        activity_or_location="Mirissa beach",
        rating="low",
        reason="too crowded",
        sentiment="negative",
    )
    with patch("tourist_companion_ai.db.repositories.get_authenticated_client", return_value=mock_client):
        UserDataRepository().save_feedback(feedback)

    assert mock_table.insert.called


def test_repository_blocks_cross_user_profile_fetch() -> None:
    save_session(
        AuthSession(
            user_id="11111111-1111-1111-1111-111111111111",
            email="traveller@example.com",
            access_token="access",
            refresh_token="refresh",
        )
    )

    with pytest.raises(ValueError):
        UserDataRepository().get_profile("22222222-2222-2222-2222-222222222222")
